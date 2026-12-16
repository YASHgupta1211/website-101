"""Safe account-owned progress details; no provider messages or queue identities."""
import time

from app.services.recognition import PHOTO_GUIDANCE


def progress(job):
    status = job['status']
    message = ''
    retry_after = 0
    if status in ('received', 'queued'):
        retry_after = max(0, int(job.get('available_at') or 0) - int(time.time()))
        message = ('The image service is busy. Your request is saved and will retry automatically.'
                   if job.get('error_code') == 'PROVIDER_RATE_LIMIT' else
                   'Your request is safely queued. You can leave this page and return later.')
    elif status == 'processing':
        message = 'Creating your image. You can leave this page and return later.'
    elif status == 'failed':
        message = ('The image service remained busy. Any reserved credit has been returned.'
                   if job.get('error_code') == 'PROVIDER_RATE_LIMIT_EXHAUSTED' else
                   'This image could not be completed. Any reserved credit has been returned.')
        issue = (job.get('error_code') or '').removeprefix('PHOTO_').lower()
        if issue in PHOTO_GUIDANCE:
            message = PHOTO_GUIDANCE[issue] + ' No credits spent.'
    return {'message': message, 'retry_after': retry_after}
