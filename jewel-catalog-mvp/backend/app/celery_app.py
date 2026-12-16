"""Redis-backed execution; database claims remain authoritative, not Celery results."""
import asyncio
import logging
import os
import ssl
from functools import lru_cache
from pathlib import Path

from celery import Celery
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / '.env')

from app.job_dispatch import redis_url
from app.job_policy import validate_deployment
from app import worker
from app.maintenance import cleanup_once
from app.persistence import get_repository

logger = logging.getLogger(__name__)


def make_celery():
    broker = redis_url('CELERY_BROKER_URL')
    app = Celery('jewel_studio', broker=broker)
    app.conf.update(
        task_default_queue='jewel.jobs',
        task_serializer='json', accept_content=['json'], result_serializer='json',
        task_ignore_result=True, task_store_errors_even_if_ignored=False,
        task_acks_late=True, task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1, worker_hijack_root_logger=False,
        broker_connection_timeout=2, broker_connection_retry_on_startup=True,
        task_publish_retry=False,
        broker_transport_options={'visibility_timeout': 3600, 'global_keyprefix': 'jewel:broker:',
                                  'socket_connect_timeout': 2, 'socket_timeout': 2,
                                  'retry_on_timeout': False, 'max_retries': 0},
        visibility_timeout=3600,
        broker_use_ssl={'ssl_cert_reqs': ssl.CERT_REQUIRED} if broker.startswith('rediss:') else None,
        timezone='UTC', enable_utc=True,
        beat_schedule={
            'recover-durable-jobs': {'task': 'jewel.recover_jobs', 'schedule': 15.0, 'options': {'expires': 30}},
            'retain-private-images': {'task': 'jewel.cleanup', 'schedule': 3600.0, 'options': {'expires': 3600}},
            'whatsapp-deliveries': {'task': 'jewel.whatsapp_deliver', 'schedule': 10.0, 'options': {'expires': 20}},
        },
    )
    return app


celery_app = make_celery()


@lru_cache(maxsize=1)
def initialize_runtime(database, backend):
    validate_deployment()
    get_repository(database).initialize()


def ensure_runtime():
    initialize_runtime(worker.DB_PATH, os.getenv('DATA_BACKEND', 'sqlite'))


@celery_app.task(name='jewel.process_job')
def run_job(job_id=None):
    try:
        ensure_runtime()
        # Existing atomic claim, heartbeat, credit settlement and bounded mock
        # retries also protect against duplicate/redelivered Celery messages.
        asyncio.run(worker.process_job(job_id))
    except Exception as error:
        logger.error('Job execution deferred (%s).', type(error).__name__)


@celery_app.task(name='jewel.recover_jobs')
def recover_jobs():
    async def drain():
        # Bounded sweep includes expired leases and submissions whose broker
        # notification was lost. Retries respect database available_at.
        for _ in range(10):
            if not await worker.process_job():
                break
    try:
        ensure_runtime()
        asyncio.run(drain())
    except Exception as error:
        logger.error('Job recovery deferred (%s).', type(error).__name__)


@celery_app.task(name='jewel.cleanup')
def retain_images():
    try:
        ensure_runtime()
        cleanup_once(worker.DB_PATH)
        from app.whatsapp_store import whatsapp_enabled
        if whatsapp_enabled():
            from app.whatsapp_bot import prune_messages
            prune_messages()
    except Exception as error:
        logger.error('Retention cleanup deferred (%s).', type(error).__name__)


@celery_app.task(name='jewel.whatsapp_deliver')
def deliver_whatsapp():
    # Sends finished WhatsApp requests; the chat row's delivery claim prevents duplicates.
    try:
        ensure_runtime()
        from app.whatsapp_bot import deliver_ready
        deliver_ready()
    except Exception as error:
        logger.error('WhatsApp delivery deferred (%s).', type(error).__name__)
