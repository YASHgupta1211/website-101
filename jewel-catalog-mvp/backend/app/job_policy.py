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


def invited_uids():
    return {uid.strip() for uid in os.getenv('PILOT_ALLOWED_UIDS', '').split(',') if uid.strip()}


def email_only_pilot():
    return os.getenv('PILOT_EMAIL_ONLY') == '1'


def check_invitation(uid):
    invited = invited_uids()
    if invited and uid not in invited:
        raise SubmissionError('INVITE_REQUIRED')


def check_generation_enabled():
    if os.getenv('GENERATION_SUBMISSIONS_ENABLED', '1') != '1':
        from fastapi import HTTPException
        raise HTTPException(503, 'New image requests are paused. You can still check your existing requests.')


def generation_upload_concurrency():
    limit = int(os.getenv('GENERATION_UPLOAD_CONCURRENCY', '2'))
    if not 2 <= limit <= 10:
        raise ValueError('GENERATION_UPLOAD_CONCURRENCY must be between 2 and 10.')
    return limit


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
    from app.services.provider_limits import ProviderLimits
    ProviderLimits.from_env()
    from urllib.parse import urlparse
    from app.job_dispatch import job_executor, redis_url
    if os.getenv('PUBLIC_DEMO_MODE') == '1' or os.getenv('APP_ENV') == 'shared_demo':
        from app.shared_demo import validate_demo
        validate_demo()
    if job_executor() == 'celery':
        redis_url('CELERY_BROKER_URL')
    if os.getenv('REDIS_CACHE_URL'):
        redis_url('REDIS_CACHE_URL')
    mode = os.getenv('GENERATION_MODE', 'mock')
    if mode not in ('mock', 'real'):
        raise ValueError('GENERATION_MODE must be mock or real.')
    from app.services.image_generation import image_quality
    image_quality()
    if email_only_pilot() and (not invited_uids() or os.getenv('CHECKOUT_ENABLED') == '1'):
        raise ValueError('The email-only pilot requires an invite list and disabled checkout.')
    limits = PilotLimits.from_env()
    generation_upload_concurrency()
    subscription = os.getenv('PREMIUM_SUBSCRIPTION_MODE', 'off').strip().lower()
    if subscription not in ('off', 'mock'):
        raise ValueError('PREMIUM_SUBSCRIPTION_MODE must be off or mock.')
    share_test = os.getenv('PREMIUM_TEST_ON_TEMPORARY_SHARE') == '1'
    if share_test and (os.getenv('RENDER') or subscription != 'mock'):
        raise ValueError('PREMIUM_TEST_ON_TEMPORARY_SHARE is only for the temporary share link with mock subscriptions.')
    if subscription == 'mock' and (os.getenv('APP_ENV') == 'production' or os.getenv('DATA_BACKEND', 'sqlite') != 'sqlite') and not share_test:
        raise ValueError('Mock Premium subscriptions are only for local SQLite testing or the temporary share link.')
    whatsapp_settings = ('WHATSAPP_ACCESS_TOKEN', 'WHATSAPP_PHONE_NUMBER_ID')
    if any(os.getenv(name, '').strip() for name in whatsapp_settings):
        missing = [name for name in (*whatsapp_settings, 'WHATSAPP_APP_SECRET', 'WHATSAPP_VERIFY_TOKEN')
                   if not os.getenv(name, '').strip()]
        if missing:
            raise ValueError('The WhatsApp bot also needs ' + ', '.join(missing) + '.')
    if os.getenv('APP_ENV') != 'production':
        return
    if os.getenv('DATA_BACKEND') != 'supabase':
        raise ValueError('Production requires the configured Supabase backend.')
    origins = [origin.strip() for origin in os.getenv('ALLOWED_ORIGINS', '').split(',') if origin.strip()]
    urls = [urlparse(origin) for origin in origins]
    if not urls or any(url.scheme != 'https' or not url.hostname or url.path or url.query
                       or url.fragment or url.username is not None for url in urls):
        raise ValueError('Production ALLOWED_ORIGINS must contain exact HTTPS origins.')
    if os.getenv('FIREBASE_AUTH_EMULATOR_HOST'):
        raise ValueError('Production cannot use the Firebase emulator.')
    if mode == 'real' and not os.getenv('OPENAI_API_KEY'):
        raise ValueError('Live generation requires its provider credential.')
    if mode == 'real' and os.getenv('GENERATION_SUBMISSIONS_ENABLED', '1') == '1':
        if not limits.daily_global:
            raise ValueError('Live production generation requires a positive global daily limit.')
        if not limits.daily_user and not invited_uids():
            raise ValueError('Live production generation requires a positive account daily limit or an invite list.')
