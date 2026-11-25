"""Pilot limits and generation settings, shared by local and cloud backends."""
import os
from dataclasses import dataclass


MESSAGES = {
    'INSUFFICIENT_CREDITS': 'You have no image credits left. Open your wallet to see plans.',
    'DAILY_LIMIT': 'You have reached your daily image-request limit. Please try again tomorrow.',
    'GLOBAL_LIMIT': 'The studio has reached its daily request limit. Please try again tomorrow.',
    'RATE_LIMIT': 'Please wait a moment before creating another request.',
    'ACTIVE_LIMIT': 'Please wait for your current image request to finish.',
    'IDEMPOTENCY_MISMATCH': 'This request reference was already used with different photo or preferences.',
    'INVITE_REQUIRED': 'This preview is currently available to invited accounts only.',
}


class SubmissionError(RuntimeError):
    def __init__(self, code):
        self.code = code
        self.status_code = 402 if code == 'INSUFFICIENT_CREDITS' else 409 if code == 'IDEMPOTENCY_MISMATCH' else 403 if code == 'INVITE_REQUIRED' else 429
        super().__init__(MESSAGES[code])


@dataclass(frozen=True)
class PilotLimits:
    daily_user: int = 0
    daily_global: int = 0
    interval_seconds: int = 15
    active_user: int = 1

    @classmethod
    def from_env(cls):
        return cls(
            daily_user=max(0, int(os.getenv('DAILY_USER_LIMIT', '0'))),
            daily_global=max(0, int(os.getenv('DAILY_GLOBAL_LIMIT', '0'))),
            interval_seconds=max(0, int(os.getenv('SUBMISSION_INTERVAL_SECONDS', '15'))),
            active_user=max(1, int(os.getenv('ACTIVE_USER_LIMIT', '1'))),
        )

    def rpc_values(self):
        # SQL count >= NULL is not true, disabling only that quota. Compatible
        # with deployed catalog_reserve functions; no schema migration needed.
        return {'p_daily_user': self.daily_user or None, 'p_daily_global': self.daily_global or None,
                'p_interval': self.interval_seconds, 'p_active_user': self.active_user}


def check_invitation(uid):
    invited = {value.strip() for value in os.getenv('PILOT_ALLOWED_UIDS', '').split(',') if value.strip()}
    if invited and uid not in invited:
        raise SubmissionError('INVITE_REQUIRED')


def check_submission(rows, owner_id, now, limits):
    today = now - now % 86400
    daily = [row for row in rows if row.get('submitted_at', 0) >= today]
    owned = [row for row in daily if row['owner_id'] == owner_id]
    if limits.daily_user and len(owned) >= limits.daily_user:
        raise SubmissionError('DAILY_LIMIT')
    if limits.daily_global and len(daily) >= limits.daily_global:
        raise SubmissionError('GLOBAL_LIMIT')
    if limits.interval_seconds and any(row['owner_id'] == owner_id and row.get('submitted_at', 0) > now - limits.interval_seconds for row in rows):
        raise SubmissionError('RATE_LIMIT')
    active = len({row.get('batch_id') or row.get('job_id') or f'legacy-row:{index}' for index, row in enumerate(rows) if row['owner_id'] == owner_id and row['status'] in ('received', 'queued', 'processing')})
    if active >= limits.active_user:
        raise SubmissionError('ACTIVE_LIMIT')


def validate_deployment():
    from urllib.parse import urlparse
    from app.job_dispatch import job_executor, redis_url
    if job_executor() == 'celery':
        redis_url('CELERY_BROKER_URL')
    if os.getenv('REDIS_CACHE_URL'):
        redis_url('REDIS_CACHE_URL')
    mode = os.getenv('GENERATION_MODE', 'mock')
    if mode not in ('mock', 'real'):
        raise ValueError('GENERATION_MODE must be mock or real.')
    PilotLimits.from_env()
    if os.getenv('APP_ENV') != 'production':
        return
    if os.getenv('DATA_BACKEND') != 'supabase':
        raise ValueError('Production requires the configured Supabase backend.')
    origins = [origin.strip() for origin in os.getenv('ALLOWED_ORIGINS', '').split(',') if origin.strip()]
    if not origins or any(urlparse(origin).scheme != 'https' or not urlparse(origin).hostname or urlparse(origin).path for origin in origins):
        raise ValueError('Production ALLOWED_ORIGINS must contain exact HTTPS origins.')
    if os.getenv('FIREBASE_AUTH_EMULATOR_HOST'):
        raise ValueError('Production cannot use the Firebase emulator.')
    if mode == 'real' and not os.getenv('OPENAI_API_KEY'):
        raise ValueError('Live generation requires its provider credential.')
