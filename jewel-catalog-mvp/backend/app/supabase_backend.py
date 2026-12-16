"""Backend-only Supabase REST and private object storage access.

Firebase token verification and owner filters remain in FastAPI. Browser roles
have no table privileges; only the backend secret can access these resources.
"""
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx
from app.job_policy import MESSAGES, SubmissionError


class DataStoreError(RuntimeError):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


class SupabaseAPI:
    def __init__(self):
        self.url = os.getenv('SUPABASE_URL', '').rstrip('/')
        key = os.getenv('SUPABASE_SECRET_KEY', '').strip()
        parsed = urlparse(self.url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.query or parsed.fragment or parsed.path:
            raise DataStoreError('Configure SUPABASE_URL with your HTTPS project origin.')
        if not key:
            raise DataStoreError('Configure the backend SUPABASE_SECRET_KEY.')
        self.headers = {'apikey': key}
        if key.startswith('eyJ'):
            try:
                import base64
                payload = key.split('.')[1]
                claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
                if claims.get('role') != 'service_role':
                    raise ValueError()
            except (ValueError, IndexError, TypeError, AttributeError):
                raise DataStoreError('Use a backend secret or legacy service_role key.') from None
            self.headers['Authorization'] = f'Bearer {key}'
        elif not key.startswith('sb_secret_'):
            raise DataStoreError('Use a backend secret or legacy service_role key.')
        self.bucket = os.getenv('SUPABASE_STORAGE_BUCKET', 'jewel-studio-private')

    def request(self, method, path, **kwargs):
        headers = {**self.headers, **kwargs.pop('headers', {})}
        try:
            with httpx.Client(timeout=30, follow_redirects=False) as client:
                response = client.request(method, self.url + path, headers=headers, **kwargs)
        except httpx.RequestError:
            raise DataStoreError('Cloud data is temporarily unavailable. Please try again.') from None
        if not response.is_success:
            if response.status_code in (402, 403, 409, 429):
                try:
                    code = response.json().get('message')
                except (ValueError, AttributeError):
                    code = None
                if code in MESSAGES:
                    raise SubmissionError(code)
            # Do not expose credentials, signed URLs, upstream bodies, or user data.
            raise DataStoreError(f'Cloud data request failed (HTTP {response.status_code}).', response.status_code)
        return response

    def rows(self, table, params):
        return self.request('GET', f'/rest/v1/{table}', params=params).json()

    def insert(self, table, values, conflict=None, ignore=False):
        headers = {}
        params = {}
        if conflict:
            params['on_conflict'] = conflict
            resolution = 'ignore' if ignore else 'merge'
            headers['Prefer'] = f'resolution={resolution}-duplicates'
        self.request('POST', f'/rest/v1/{table}', params=params, headers=headers, json=values)


class SupabaseRepository:
    def __init__(self):
        self.api = SupabaseAPI()

    def initialize(self):
        for table, columns in {
            'jobs': 'job_id,request_key,lease_token,deleted_at,photo_check',
            'users': 'uid,city,studio_role,age_range,name_confirmed,avatar_version',
            'mock_sessions': 'session_id',
        }.items():
            self.api.rows(table, {'select': columns, 'limit': '0'})
        bucket = self.api.request('GET', '/storage/v1/bucket/' + quote(self.api.bucket, safe='')).json()
        if bucket.get('public') is not False:
            raise DataStoreError('The configured Supabase bucket must be private.')
        self.api.rows('shop_entitlements', {'select': 'shop_id,expires_at', 'limit': '0'})
        if os.getenv('GENERATION_MODE', 'mock') == 'real':
            self.api.rows('generation_dispatch', {'select': 'id,next_at', 'limit': '0'})

    def create_job(self, job):
        self.api.insert('jobs', job)

    def reserve_job(self, job, limits):
        # Fail closed if the wallet migration is absent, before a billable job.
        if job.get('generation_mode') == 'real':
            self.get_wallet(job['owner_id'])
        result = self.api.request('POST', '/rest/v1/rpc/catalog_reserve', json={'p_job': job, **limits.rpc_values()}).json()
        return result['job'], result['created']

    def reserve_batch(self, jobs, batch_id, fingerprint, limits):
        if any(job.get('generation_mode') == 'real' for job in jobs):
            self.get_wallet(jobs[0]['owner_id'])
        result = self.api.request('POST', '/rest/v1/rpc/catalog_reserve_batch', json={
            'p_jobs': jobs, 'p_batch_id': batch_id, 'p_hash': fingerprint, **limits.rpc_values()}).json()
        return result['jobs'], result['created']

    def get_batch_jobs(self, batch_id, owner):
        return self.api.rows('jobs', {'select': '*', 'batch_id': f'eq.{batch_id}', 'owner_id': f'eq.{owner}',
            'deleted_at': 'eq.0', 'order': 'created_at.asc,job_id.asc', 'limit': '40'})

    def change_photo_check(self, job, previous, value):
        group = 'batch_id' if job.get('batch_id') else 'job_id'
        rows = self.api.request('PATCH', '/rest/v1/jobs',
            params={'owner_id': f"eq.{job['owner_id']}", group: f'eq.{job[group]}',
                    'photo_check': 'is.null' if previous is None else f'eq.{previous}', 'select': 'job_id'},
            headers={'Prefer': 'return=representation'}, json={'photo_check': value}).json()
        return bool(rows)

    def activate_batch(self, batch_id, owner):
        self.api.request('POST', '/rest/v1/rpc/catalog_activate_batch', json={'p_batch_id': batch_id, 'p_owner': owner})

    def cancel_batch_upload(self, batch_id, owner):
        return self.api.request('POST', '/rest/v1/rpc/catalog_cancel_batch_upload', json={'p_batch_id': batch_id, 'p_owner': owner}).json()['cancelled']

    def get_wallet(self, owner_id):
        return self.api.request('POST', '/rest/v1/rpc/catalog_wallet', json={'p_owner': owner_id}).json()

    def set_source(self, job_id, location):
        self.api.request('PATCH', '/rest/v1/jobs', params={'job_id': f'eq.{job_id}', 'source_ready': 'eq.false'}, json={'image_path': location})

    def activate_job(self, job_id):
        self.api.request('PATCH', '/rest/v1/jobs', params={'job_id': f'eq.{job_id}', 'status': 'eq.received'}, json={'source_ready': True})

    def claim_job(self, job_id=None, lease_seconds=120):
        return self.api.request('POST', '/rest/v1/rpc/catalog_claim', json={'p_job_id': job_id, 'p_lease_seconds': lease_seconds}).json()

    def claim_generation_job(self, job_id, limits):
        return self.api.request('POST', '/rest/v1/rpc/catalog_provider_claim', json={
            'p_job_id': job_id, 'p_concurrency': limits.concurrency, 'p_interval': limits.interval}).json()

    def retry_rate_limited_job(self, job_id, token, delay, exhausted=False):
        return self.api.request('POST', '/rest/v1/rpc/catalog_provider_retry', json={
            'p_job_id': job_id, 'p_token': token, 'p_delay': delay, 'p_exhausted': exhausted}).json()

    def renew_lease(self, job_id, token, lease_seconds=120):
        return self.api.request('POST', '/rest/v1/rpc/catalog_renew', json={'p_job_id': job_id, 'p_token': token, 'p_lease_seconds': lease_seconds}).json()

    def finish_job(self, job_id, token, status, error_code=None):
        return self.api.request('POST', '/rest/v1/rpc/catalog_finish', json={'p_job_id': job_id, 'p_token': token, 'p_status': status, 'p_error': error_code}).json()

    def retry_job(self, job_id, token, delay):
        self.api.request('POST', '/rest/v1/rpc/catalog_retry', json={'p_job_id': job_id, 'p_token': token, 'p_delay': delay})

    def get_job(self, job_id, owner_id=None):
        params = {'select': '*', 'job_id': f'eq.{job_id}', 'limit': '1'}
        if owner_id is not None:
            params['owner_id'] = f'eq.{owner_id}'
            params['deleted_at'] = 'eq.0'
        rows = self.api.rows('jobs', params)
        return rows[0] if rows else None

    def list_jobs(self, owner_id, limit):
        return self.list_jobs_page(owner_id, limit, None)

    def list_jobs_page(self, owner_id, limit, before, view=None):
        params = {'select': '*', 'owner_id': f'eq.{owner_id}', 'deleted_at': 'eq.0',
                  'order': 'created_at.desc,job_id.desc', 'limit': str(limit)}
        if view == 'failed':
            params['status'] = 'eq.failed'
        elif view == 'creations':
            params['status'] = 'neq.failed'
        if before is not None:
            # Quoted values keep a pagination cursor inside the PostgREST comparison.
            created_at, job_id = (json.dumps(value, ensure_ascii=False) for value in before)
            params['or'] = f'(created_at.lt.{created_at},and(created_at.eq.{created_at},job_id.lt.{job_id}))'
        return self.api.rows('jobs', params)

    def update_status(self, job_id, status):
        self.api.request('PATCH', '/rest/v1/jobs', params={'job_id': f'eq.{job_id}'}, json={'status': status})

    def mark_deleted(self, job_id, owner_id):
        rows = self.api.request('PATCH', '/rest/v1/jobs', params={'job_id': f'eq.{job_id}', 'owner_id': f'eq.{owner_id}', 'deleted_at': 'eq.0', 'status': 'not.in.(received,queued,processing)'}, headers={'Prefer': 'return=representation'}, json={'deleted_at': int(time.time())}).json()
        if rows:
            return True
        if self.get_job(job_id, owner_id):
            raise ValueError('Wait for this request to finish before deleting it.')
        return False

    def expire_before(self, cutoff):
        self.api.request('PATCH', '/rest/v1/jobs', params={'deleted_at': 'eq.0', 'submitted_at': f'lt.{cutoff}', 'and': '(submitted_at.gt.0)', 'status': 'not.in.(received,queued,processing)'}, json={'deleted_at': int(time.time())})

    def purge_candidates(self):
        return self.api.rows('jobs', {'select': '*', 'deleted_at': 'gt.0', 'purged_at': 'eq.0', 'limit': '20'})

    def source_in_use(self, location):
        jobs = self.api.rows('jobs', {'select': 'job_id', 'image_path': f'eq.{location}', 'deleted_at': 'eq.0', 'limit': '1'})
        sessions = self.api.rows('mock_sessions', {'select': 'session_id', 'image_path': f'eq.{location}', 'limit': '1'})
        chats = []
        from app.whatsapp_store import whatsapp_enabled
        if whatsapp_enabled():
            # The chat table exists only after SQL 019, which WhatsApp requires.
            chats = self.api.rows('whatsapp_conversations', {'select': 'wa_key', 'image_path': f'eq.{location}', 'limit': '1'})
        return bool(jobs or sessions or chats)

    def mark_purged(self, job_id):
        self.api.request('PATCH', '/rest/v1/jobs', params={'job_id': f'eq.{job_id}', 'deleted_at': 'gt.0'}, json={'purged_at': int(time.time()), 'image_path': '', 'filename': '', 'preferences_json': '{}'})

    def get_profile(self, uid, name):
        self.api.insert('users', {'uid': uid, 'name': name}, conflict='uid', ignore=True)
        rows = self.api.rows('users', {'select': '*', 'uid': f'eq.{uid}', 'limit': '1'})
        if not rows:
            raise DataStoreError('Your profile could not be loaded.')
        return rows[0]

    def save_profile(self, uid, name, business, *, city=None, studio_role=None, age_range=None):
        values = {'uid': uid, 'name': name, 'business': business, 'name_confirmed': True}
        values.update({key: value for key, value in {'city': city, 'studio_role': studio_role, 'age_range': age_range}.items() if value is not None})
        self.api.insert('users', values, conflict='uid')

    def reconcile_onboarding(self, uid, email_key, phone_verified, phone_key=None):
        if phone_key is None:
            # Email-only claims keep using the 017 function, so they work before SQL 019 is applied.
            return self.api.request('POST', '/rest/v1/rpc/catalog_reconcile_profile_credits', json={
                'p_owner': uid, 'p_email_key': email_key, 'p_phone_verified': phone_verified,
            }).json()
        # Phone-number claims (WhatsApp accounts) need SQL 019; no silent fallback.
        return self.api.request('POST', '/rest/v1/rpc/catalog_reconcile_contact_credits', json={
            'p_owner': uid, 'p_email_key': email_key, 'p_phone_key': phone_key, 'p_phone_verified': phone_verified,
        }).json()

    def swap_profile_avatar(self, uid, version):
        return self.api.request('POST', '/rest/v1/rpc/catalog_swap_profile_avatar', json={
            'p_owner': uid, 'p_version': version,
        }).json()

    def create_session(self, session):
        self.api.insert('mock_sessions', {**session, 'status': 'awaiting_photo', 'answers_json': '{}'})

    def get_session(self, session_id, owner_id):
        rows = self.api.rows('mock_sessions', {'select': '*', 'session_id': f'eq.{session_id}', 'owner_id': f'eq.{owner_id}', 'limit': '1'})
        return rows[0] if rows else None

    def update_session(self, session_id, owner_id, values):
        self.api.request('PATCH', '/rest/v1/mock_sessions', params={'session_id': f'eq.{session_id}', 'owner_id': f'eq.{owner_id}'}, json=values)


class SupabaseFiles:
    def __init__(self):
        self.api = SupabaseAPI()

    def location(self, owner_id, job_id, filename):
        owner = hashlib.sha256((owner_id or 'legacy-anonymous').encode()).hexdigest()
        return f'supabase://{self.api.bucket}/{owner}/{job_id}/{filename}'

    def object_path(self, location):
        prefix = f'supabase://{self.api.bucket}/'
        if not location.startswith(prefix):
            raise DataStoreError('The image does not belong to the configured cloud bucket.')
        return quote(self.api.bucket, safe='') + '/' + quote(location[len(prefix):], safe='/')

    def write(self, location, data, content_type='image/png'):
        self.api.request('POST', '/storage/v1/object/' + self.object_path(location), content=data, headers={'Content-Type': content_type, 'x-upsert': 'true', 'Cache-Control': 'no-store'})

    def read(self, location):
        try:
            return self.api.request('GET', '/storage/v1/object/authenticated/' + self.object_path(location)).content
        except DataStoreError as error:
            if error.status_code == 404:
                raise FileNotFoundError('Image is unavailable.') from None
            raise

    def delete(self, location):
        object_path = self.object_path(location)
        prefix = object_path.split('/', 1)[1]
        from urllib.parse import unquote
        self.api.request('DELETE', '/storage/v1/object/' + quote(self.api.bucket, safe=''), json={'prefixes': [unquote(prefix)]})

    def save_source(self, owner_id, job_id, data):
        location = self.location(owner_id, job_id, 'source.png')
        self.write(location, data)
        return location

    def save_output(self, owner_id, job_id, data, mock=False):
        location = self.location(owner_id, job_id, 'prompt.txt' if mock else 'result.png')
        self.write(location, data, 'text/plain; charset=utf-8' if mock else 'image/png')


class LocalFiles:
    def __init__(self, uploads, generated):
        self.uploads = Path(uploads)
        self.generated = Path(generated)

    def delete(self, location):
        Path(location).unlink(missing_ok=True)

    def save_source(self, owner_id, job_id, data):
        self.uploads.mkdir(parents=True, exist_ok=True)
        location = self.uploads / f'{job_id}.png'
        from uuid import uuid4
        temporary = self.uploads / f'.{job_id}-{uuid4().hex}.tmp'
        try:
            temporary.write_bytes(data)
            temporary.replace(location)
        finally:
            temporary.unlink(missing_ok=True)
        return str(location)

    def read(self, location):
        return Path(location).read_bytes()

    def write(self, location, data, content_type='image/png'):
        from uuid import uuid4
        target = Path(location)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f'.{target.stem}-{uuid4().hex}.tmp')
        try:
            temporary.write_bytes(data)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)

    def save_output(self, owner_id, job_id, data, mock=False):
        self.generated.mkdir(parents=True, exist_ok=True)
        (self.generated / f"{job_id}.{'txt' if mock else 'png'}").write_bytes(data)

    def location(self, owner_id, job_id, filename):
        return str(self.generated / f'{job_id}{Path(filename).suffix}')


def get_files(uploads=Path('uploads'), generated=Path('generated')):
    backend = os.getenv('DATA_BACKEND', 'sqlite').strip().lower()
    if backend == 'supabase':
        return SupabaseFiles()
    if backend != 'sqlite':
        raise DataStoreError('DATA_BACKEND must be sqlite or supabase.')
    return LocalFiles(uploads, generated)
