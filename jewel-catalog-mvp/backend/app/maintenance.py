"""Retryable private-file cleanup. Call from the service or the command line."""
import asyncio
import logging
import os
import time
from pathlib import Path

from app.persistence import get_repository
from app.shared_demo import demo_enabled
from app.supabase_backend import get_files

logger = logging.getLogger(__name__)


def cleanup_once(database=Path('jobs.db')):
    repository = get_repository(database)
    files = get_files()
    if demo_enabled():
        days = max(1, int(os.getenv('IMAGE_RETENTION_DAYS', '30')))
        repository.expire_before(int(time.time()) - days * 86400)
    count = 0
    for job in repository.purge_candidates():
        try:
            if job['image_path'] and not repository.source_in_use(job['image_path']):
                files.delete(job['image_path'])
            for filename in ('result.png', 'prompt.txt'):
                files.delete(files.location(job['owner_id'], job['job_id'], filename))
            repository.mark_purged(job['job_id'])
            count += 1
        except Exception as error:
            logger.error('File cleanup deferred for job %s (%s).', job['job_id'], type(error).__name__)
    return count


async def maintenance_loop():
    while True:
        try:
            await asyncio.to_thread(cleanup_once)
        except Exception as error:
            logger.error('Private-file cleanup unavailable (%s).', type(error).__name__)
        await asyncio.sleep(3600)


if __name__ == '__main__':
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / '.env')
    print(f'Cleaned {cleanup_once()} deleted or expired requests.')
