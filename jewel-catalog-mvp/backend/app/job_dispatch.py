"""Notify an executor only after the database and source image are durable."""
import asyncio
import logging
import os
from urllib.parse import urlparse


logger = logging.getLogger(__name__)


def job_executor():
    executor = os.getenv('JOB_EXECUTOR', 'inline')
    if executor not in ('inline', 'celery'):
        raise ValueError('JOB_EXECUTOR must be inline or celery.')
    return executor


def redis_url(variable):
    value = os.getenv(variable, '')
    try:
        parsed = urlparse(value)
        valid = parsed.scheme in ('redis', 'rediss') and parsed.hostname and parsed.port != 0
    except ValueError:
        valid = False
    if not valid:
        # Never echo a URL that could contain a password.
        raise ValueError(f'{variable} must be a Redis connection URL.')
    return value


def enqueue_saved_job(job_id, local_queue):
    if job_executor() == 'inline':
        local_queue.put_nowait(job_id)
        return True
    try:
        from app.celery_app import celery_app
        celery_app.send_task('jewel.process_job', args=[job_id], retry=False)
        return True
    except Exception as error:
        # The accepted database row is the outbox. Beat recovers it when the
        # broker returns. Do not turn a persisted submission into a retryable 500.
        logger.warning('Job dispatch deferred (%s). Database recovery will retry notification.', type(error).__name__)
        return False


async def notify_saved_job(job_id, local_queue):
    if job_executor() == 'inline':
        return enqueue_saved_job(job_id, local_queue)
    return await asyncio.to_thread(enqueue_saved_job, job_id, local_queue)
