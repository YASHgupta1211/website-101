"""Persistent background jobs, shared provider admission and bounded safe retries."""
import asyncio
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from app.persistence import get_repository
from app.supabase_backend import DataStoreError, get_files
from app.services.image_generation import generate_catalog_image
from app.services.preferences import SURPRISE_SHOT
from app.services.prompt_builder import build_catalog_prompt
from app.services.recognition import source_check
from app.services.provider_limits import ProviderLimits, rate_limit_delay

MOCK_GENERATION = os.getenv('GENERATION_MODE', 'mock') != 'real'
DB_PATH = Path('jobs.db')
GENERATED_DIR = Path('generated')
# This is a wake-up hint only. The database is the source of queued work.
job_queue: asyncio.Queue[str] = asyncio.Queue()
logger = logging.getLogger(__name__)


def get_job_data(job_id: str) -> tuple[str, dict]:
    job = get_repository(DB_PATH).get_job(job_id)
    if job is None:
        raise ValueError('Job not found.')
    return job['image_path'], json.loads(job['preferences_json'])


def update_status(job_id: str, status: str) -> None:
    get_repository(DB_PATH).update_status(job_id, status)


def process_saved_job(job):
    repository = get_repository(DB_PATH)
    job_id, token = job['job_id'], job['lease_token']
    preferences = json.loads(job['preferences_json'])
    if not preferences:
        raise ValueError('Customer preferences are missing.')
    # Server-side only (clients cannot send it): each job gets its own art direction,
    # and a retried job rebuilds the same brief.
    preferences['variation_seed'] = job_id
    files = get_files(generated=GENERATED_DIR)
    if job['generation_mode'] == 'mock':
        files.save_output(job['owner_id'], job_id, build_catalog_prompt(preferences).encode('utf-8'), mock=True)
        repository.finish_job(job_id, token, 'mock_completed')
        return
    if MOCK_GENERATION:
        raise ValueError('Live generation is disabled.')
    with TemporaryDirectory(prefix='jewel-generation-') as directory:
        input_path = Path(directory) / 'source.png'
        output_path = Path(directory) / 'result.png'
        input_path.write_bytes(files.read(job['image_path']))
        if preferences.get('shot_style'):
            surprise = preferences['shot_style'] == SURPRISE_SHOT
            check = source_check(repository, job, input_path, preferences['jewellery_type'], surprise)
            if check['decision'] != 'clear':
                repository.finish_job(job_id, token, 'failed', 'PHOTO_' + check['decision'].upper())
                return
            preferences['visual_evidence'] = check['features']
            if check.get('profile'):
                # Server-side only: what the piece is made of, so the brief lights it correctly.
                preferences['piece_profile'] = check['profile']
            if surprise and check.get('concept'):
                # Server-side only, like variation_seed: clients can never send it.
                preferences['surprise_concept'] = check['concept']
        generate_catalog_image(input_path, output_path, preferences)
        files.save_output(job['owner_id'], job_id, output_path.read_bytes())
    repository.finish_job(job_id, token, 'completed')


async def heartbeat(job):
    while True:
        await asyncio.sleep(30)
        try:
            renewed = await asyncio.to_thread(get_repository(DB_PATH).renew_lease, job['job_id'], job['lease_token'])
            if not renewed:
                return
        except Exception:
            logger.warning('Lease renewal failed for job %s.', job['job_id'])


async def process_job(job_id=None):
    repository = get_repository(DB_PATH)
    if MOCK_GENERATION:
        job = await asyncio.to_thread(repository.claim_job, job_id)
    else:
        job = await asyncio.to_thread(repository.claim_generation_job, job_id, ProviderLimits.from_env())
    if job is None:
        return False
    lease_task = asyncio.create_task(heartbeat(job))
    processing = asyncio.create_task(asyncio.to_thread(process_saved_job, job))
    try:
        await asyncio.shield(processing)
    except asyncio.CancelledError:
        # Let a running provider call finish during graceful shutdown.
        try:
            await processing
        except Exception:
            logger.error('Job %s was interrupted during shutdown.', job['job_id'])
        raise
    except Exception as exc:
        logger.error('Job %s failed (%s).', job['job_id'], type(exc).__name__)
        try:
            delay = rate_limit_delay(exc, job['attempts']) if job['generation_mode'] == 'real' else None
            if delay is not None:
                await asyncio.to_thread(repository.retry_rate_limited_job, job['job_id'], job['lease_token'], delay, job['attempts'] >= 3)
            elif isinstance(exc, DataStoreError) and job['generation_mode'] == 'mock' and job['attempts'] < 3:
                await asyncio.to_thread(repository.retry_job, job['job_id'], job['lease_token'], 10 * job['attempts'])
            else:
                await asyncio.to_thread(repository.finish_job, job['job_id'], job['lease_token'], 'failed', 'GENERATION_FAILED')
        except Exception:
            logger.error('Could not persist failure for job %s; lease recovery will handle it.', job['job_id'])
    finally:
        lease_task.cancel()
        try:
            await lease_task
        except asyncio.CancelledError:
            pass
    return True


async def worker_loop():
    while True:
        try:
            if await process_job():
                continue
        except Exception as exc:
            logger.error('Job polling unavailable (%s).', type(exc).__name__)
        try:
            await asyncio.wait_for(job_queue.get(), timeout=3)
            job_queue.task_done()
        except asyncio.TimeoutError:
            pass
