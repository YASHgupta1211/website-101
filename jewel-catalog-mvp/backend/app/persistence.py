"""Persistence shared by HTTP handlers, the worker, and mock conversations."""
import json
import os
import sqlite3
import time
import secrets
import math
from contextlib import closing
from pathlib import Path

from app.supabase_backend import SupabaseRepository
from app.job_policy import SubmissionError
from app.database_indexes import initialize_job_indexes
from app.wallet import SQLITE_SCHEMA, WELCOME_CREDITS, claim_onboarding_credits


class SQLiteRepository:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    image_path TEXT NOT NULL,
                    preferences_json TEXT NOT NULL DEFAULT '{}',
                    owner_id TEXT,
                    filename TEXT NOT NULL DEFAULT 'Jewelry photo',
                    created_at TEXT NOT NULL DEFAULT ''
                )
            """)
            columns = {
                row[1] for row in conn.execute("PRAGMA table_info(jobs)")
            }
            if "preferences_json" not in columns:
                conn.execute("""
                    ALTER TABLE jobs
                    ADD COLUMN preferences_json TEXT NOT NULL DEFAULT '{}'
                """)

            for column, declaration in {
                "owner_id": "TEXT",
                "filename": "TEXT NOT NULL DEFAULT 'Jewelry photo'",
                "created_at": "TEXT NOT NULL DEFAULT ''",
            }.items():
                if column not in columns:
                    conn.execute(f"ALTER TABLE jobs ADD COLUMN {column} {declaration}")
            conn.execute("CREATE INDEX IF NOT EXISTS jobs_owner_created ON jobs(owner_id, created_at)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    uid TEXT PRIMARY KEY,
                    name TEXT NOT NULL DEFAULT '',
                    business TEXT NOT NULL DEFAULT ''
                )
            """)

            profile_columns = {row[1] for row in conn.execute('PRAGMA table_info(users)')}
            for column, declaration in {
                'city': "TEXT NOT NULL DEFAULT ''", 'studio_role': "TEXT NOT NULL DEFAULT ''",
                'age_range': "TEXT NOT NULL DEFAULT ''", 'name_confirmed': 'INTEGER NOT NULL DEFAULT 0',
                'avatar_version': 'TEXT',
            }.items():
                if column not in profile_columns:
                    conn.execute(f'ALTER TABLE users ADD COLUMN {column} {declaration}')
            conn.execute('CREATE TABLE IF NOT EXISTS onboarding_emails (email_key TEXT PRIMARY KEY, owner_id TEXT NOT NULL)')
            conn.execute('CREATE TABLE IF NOT EXISTS onboarding_phones (phone_key TEXT PRIMARY KEY, owner_id TEXT NOT NULL)')

        with closing(sqlite3.connect(self.path)) as conn, conn:
            columns = {row[1] for row in conn.execute('PRAGMA table_info(jobs)')}
            for column, declaration in {
                'photo_check': 'TEXT', 'batch_id': 'TEXT', 'request_key': 'TEXT', 'request_hash': 'TEXT',
                'deleted_at': 'INTEGER NOT NULL DEFAULT 0', 'purged_at': 'INTEGER NOT NULL DEFAULT 0',
                'submitted_at': 'INTEGER NOT NULL DEFAULT 0',
                'source_ready': 'INTEGER NOT NULL DEFAULT 1',
                'generation_mode': "TEXT NOT NULL DEFAULT 'mock'",
                'attempts': 'INTEGER NOT NULL DEFAULT 0',
                'lease_token': 'TEXT', 'lease_until': 'INTEGER NOT NULL DEFAULT 0',
                'available_at': 'INTEGER NOT NULL DEFAULT 0', 'error_code': 'TEXT',
                'credit_state': "TEXT NOT NULL DEFAULT 'none'",
            }.items():
                if column not in columns:
                    conn.execute(f'ALTER TABLE jobs ADD COLUMN {column} {declaration}')
            conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS jobs_owner_request ON jobs(owner_id, request_key) WHERE request_key IS NOT NULL')

        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS mock_sessions (
                session_id TEXT PRIMARY KEY, status TEXT NOT NULL, image_path TEXT,
                answers_json TEXT NOT NULL DEFAULT '{}', question_index INTEGER NOT NULL DEFAULT 0,
                owner_id TEXT)""")
            columns = {row[1] for row in conn.execute('PRAGMA table_info(mock_sessions)')}
            if 'owner_id' not in columns:
                conn.execute('ALTER TABLE mock_sessions ADD COLUMN owner_id TEXT')
            initialize_job_indexes(conn)
            conn.execute('CREATE TABLE IF NOT EXISTS generation_dispatch (id INTEGER PRIMARY KEY CHECK(id=1), next_at INTEGER NOT NULL DEFAULT 0)')
            conn.execute('INSERT OR IGNORE INTO generation_dispatch(id) VALUES (1)')
        with closing(sqlite3.connect(self.path)) as conn:
            conn.executescript(SQLITE_SCHEMA)
        from app.suite_store import initialize_suite
        initialize_suite(self.path)
        from app.whatsapp_store import initialize_sqlite
        initialize_sqlite(self.path)

    def create_job(self, job):
        columns = ', '.join(job)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(f"INSERT INTO jobs ({columns}) VALUES ({', '.join('?' for _ in job)})", tuple(job.values()))

    def reserve_job(self, job, limits):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            now = int(time.time())
            conn.row_factory = sqlite3.Row
            if job.get('request_key'):
                row = conn.execute('SELECT * FROM jobs WHERE owner_id = ? AND request_key = ?', (job['owner_id'], job['request_key'])).fetchone()
                if row:
                    if row['deleted_at'] or row['request_hash'] != job['request_hash']:
                        raise SubmissionError('IDEMPOTENCY_MISMATCH')
                    return dict(row), False
            self._check_submission(conn, job['owner_id'], now, limits)
            saved = {**job, 'submitted_at': now}
            columns = ', '.join(saved)
            try:
                conn.execute(f"INSERT INTO jobs ({columns}) VALUES ({', '.join('?' for _ in saved)})", tuple(saved.values()))
            except sqlite3.IntegrityError as error:
                if str(error) == 'INSUFFICIENT_CREDITS':
                    raise SubmissionError('INSUFFICIENT_CREDITS') from None
                raise
        return self.get_job(job['job_id']), True

    @staticmethod
    def _check_submission(conn, owner_id, now, limits, count=1):
        # Keep the reservation's BEGIN IMMEDIATE lock and existing error order.
        # Only read counts/existence through indexes, never all historical jobs.
        today = now - now % 86400
        if limits.daily_user and conn.execute(
            'SELECT count(*) FROM jobs WHERE owner_id=? AND submitted_at>=?', (owner_id, today)
        ).fetchone()[0] + count > limits.daily_user:
            raise SubmissionError('DAILY_LIMIT')
        if limits.daily_global and conn.execute(
            'SELECT count(*) FROM jobs WHERE submitted_at>=?', (today,)
        ).fetchone()[0] + count > limits.daily_global:
            raise SubmissionError('GLOBAL_LIMIT')
        if limits.interval_seconds and conn.execute(
            'SELECT 1 FROM jobs WHERE owner_id=? AND submitted_at>? LIMIT 1', (owner_id, now - limits.interval_seconds)
        ).fetchone():
            raise SubmissionError('RATE_LIMIT')
        active = conn.execute(
            "SELECT count(DISTINCT coalesce(batch_id,job_id)) FROM jobs WHERE owner_id=? AND status IN ('received','queued','processing')", (owner_id,)
        ).fetchone()[0]
        if active >= limits.active_user:
            raise SubmissionError('ACTIVE_LIMIT')

    def reserve_batch(self, jobs, batch_id, fingerprint, limits):
        owner = jobs[0]['owner_id']
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.row_factory = sqlite3.Row
            existing = [dict(row) for row in conn.execute('SELECT * FROM jobs WHERE owner_id=? AND batch_id=? ORDER BY created_at,job_id', (owner, batch_id))]
            if existing:
                if len(existing) != len(jobs) or any(row['deleted_at'] or row['request_hash'] != fingerprint for row in existing):
                    raise SubmissionError('IDEMPOTENCY_MISMATCH')
                return existing, False
            now = int(time.time())
            self._check_submission(conn, owner, now, limits, len(jobs))
            try:
                for job in jobs:
                    saved = {**job, 'batch_id': batch_id, 'request_hash': fingerprint, 'submitted_at': now}
                    columns = ', '.join(saved)
                    conn.execute(f"INSERT INTO jobs ({columns}) VALUES ({', '.join('?' for _ in saved)})", tuple(saved.values()))
            except sqlite3.IntegrityError as error:
                if str(error) == 'INSUFFICIENT_CREDITS':
                    raise SubmissionError('INSUFFICIENT_CREDITS') from None
                raise
        return self.get_batch_jobs(batch_id, owner), True

    def get_batch_jobs(self, batch_id, owner):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute('SELECT * FROM jobs WHERE owner_id=? AND batch_id=? AND deleted_at=0 ORDER BY created_at,job_id', (owner, batch_id))]

    def change_photo_check(self, job, previous, value):
        group = 'batch_id' if job.get('batch_id') else 'job_id'
        with closing(sqlite3.connect(self.path)) as conn, conn:
            return conn.execute(
                f'UPDATE jobs SET photo_check=? WHERE owner_id=? AND {group}=? AND photo_check IS ?',
                (value, job['owner_id'], job[group], previous),
            ).rowcount > 0

    def activate_batch(self, batch_id, owner):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            if conn.execute("SELECT 1 FROM jobs WHERE batch_id=? AND owner_id=? AND status='received' AND image_path='' LIMIT 1", (batch_id, owner)).fetchone():
                raise ValueError('Batch sources are not ready.')
            conn.execute("UPDATE jobs SET source_ready=1 WHERE batch_id=? AND owner_id=? AND status='received'", (batch_id, owner))

    def cancel_batch_upload(self, batch_id, owner):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            rows = conn.execute('SELECT status,source_ready FROM jobs WHERE batch_id=? AND owner_id=?', (batch_id, owner)).fetchall()
            if not rows or any(ready or status not in ('received','queued','failed') for status, ready in rows):
                return False
            conn.execute("UPDATE jobs SET status='failed',error_code='UPLOAD_CANCELLED' WHERE batch_id=? AND owner_id=? AND source_ready=0 AND status IN ('received','queued')", (batch_id, owner))
        return True

    def get_wallet(self, owner_id):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('INSERT OR IGNORE INTO wallets(owner_id,balance) VALUES (?,0)', (owner_id,))
            balance = conn.execute('SELECT balance FROM wallets WHERE owner_id=?', (owner_id,)).fetchone()[0]
            conn.row_factory = sqlite3.Row
            entries = [dict(row) for row in conn.execute('SELECT amount,kind,job_id,created_at FROM wallet_entries WHERE owner_id=? ORDER BY created_at DESC,rowid DESC LIMIT 50', (owner_id,))]
            claimed = conn.execute("SELECT 1 FROM wallet_entries WHERE owner_id=? AND kind='welcome'", (owner_id,)).fetchone()
            return {'balance': balance, 'welcome_credits': WELCOME_CREDITS, 'welcome_claimed': bool(claimed), 'entries': entries}

    def set_source(self, job_id, location):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('UPDATE jobs SET image_path=? WHERE job_id=? AND source_ready=0', (location, job_id))

    def activate_job(self, job_id):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('UPDATE jobs SET source_ready = 1 WHERE job_id = ? AND status = ?', (job_id, 'received'))

    def claim_generation_job(self, job_id, limits):
        return self.claim_job(job_id, provider_limits=limits)

    def claim_job(self, job_id=None, lease_seconds=120, provider_limits=None):
        now = int(time.time())
        token = secrets.token_hex(24)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.row_factory = sqlite3.Row
            # A real provider request may already have been billed. Do not replay it.
            conn.execute("UPDATE jobs SET status='failed', error_code='INTERRUPTED_REAL_GENERATION', lease_token=NULL WHERE status='processing' AND generation_mode='real' AND lease_until < ?", (now,))
            conn.execute("UPDATE jobs SET status='failed', error_code='UPLOAD_INTERRUPTED' WHERE status IN ('received','queued') AND source_ready=0 AND submitted_at < ?", (now - 1800,))
            query = "SELECT * FROM jobs WHERE deleted_at=0 AND source_ready=1 AND status IN ('received','queued','processing') AND available_at<=? AND (status IN ('received','queued') OR (status='processing' AND lease_until<? AND generation_mode='mock'))"
            values = [now, now]
            if provider_limits is not None:
                next_at = conn.execute('SELECT next_at FROM generation_dispatch WHERE id=1').fetchone()[0]
                active = conn.execute("SELECT count(*) FROM jobs WHERE status='processing' AND generation_mode='real' AND lease_until>=?", (now,)).fetchone()[0]
                query += " AND (generation_mode!='real' OR (?<=? AND ?<?))"
                values.extend([next_at, now, active, provider_limits.concurrency])
            if job_id:
                query += ' AND job_id=?'
                values.append(job_id)
            row = conn.execute(query + ' ORDER BY submitted_at, job_id LIMIT 1', values).fetchone()
            if not row:
                return None
            if row['attempts'] >= 3:
                conn.execute("UPDATE jobs SET status='failed', error_code='RETRIES_EXHAUSTED' WHERE job_id=?", (row['job_id'],))
                return None
            conn.execute("UPDATE jobs SET status='processing', attempts=attempts+1, lease_token=?, lease_until=? WHERE job_id=?", (token, now + lease_seconds, row['job_id']))
            if provider_limits is not None and row['generation_mode'] == 'real':
                next_at = math.ceil(time.time()) + provider_limits.interval if provider_limits.interval else 0
                conn.execute('UPDATE generation_dispatch SET next_at=? WHERE id=1', (next_at,))
            result = dict(row)
            result.update(status='processing', attempts=row['attempts']+1, lease_token=token)
            return result

    def renew_lease(self, job_id, token, lease_seconds=120):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            return conn.execute("UPDATE jobs SET lease_until=? WHERE job_id=? AND lease_token=? AND status='processing'", (int(time.time())+lease_seconds, job_id, token)).rowcount == 1

    def finish_job(self, job_id, token, status, error_code=None):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            return conn.execute("UPDATE jobs SET status=?, error_code=?, lease_token=NULL, lease_until=0 WHERE job_id=? AND lease_token=? AND status='processing'", (status, error_code, job_id, token)).rowcount == 1

    def retry_job(self, job_id, token, delay):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE jobs SET status='queued', lease_token=NULL, lease_until=0, available_at=? WHERE job_id=? AND lease_token=? AND status='processing'", (int(time.time())+delay, job_id, token))

    def retry_rate_limited_job(self, job_id, token, delay, exhausted=False):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            until = math.ceil(time.time()) + delay
            changed = conn.execute("UPDATE jobs SET status=?,error_code=?,lease_token=NULL,lease_until=0,available_at=? WHERE job_id=? AND lease_token=? AND status='processing'",
                ('failed' if exhausted else 'queued', 'PROVIDER_RATE_LIMIT_EXHAUSTED' if exhausted else 'PROVIDER_RATE_LIMIT', until, job_id, token)).rowcount
            if changed:
                conn.execute('UPDATE generation_dispatch SET next_at=max(next_at,?) WHERE id=1', (until,))
            return bool(changed)

    def get_job(self, job_id, owner_id=None):
        query = 'SELECT * FROM jobs WHERE job_id = ?'
        values = [job_id]
        if owner_id is not None:
            query += ' AND owner_id = ? AND deleted_at=0'
            values.append(owner_id)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(query, values).fetchone()
        return dict(row) if row else None

    def list_jobs(self, owner_id, limit):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute(
                'SELECT * FROM jobs WHERE owner_id = ? AND deleted_at=0 ORDER BY created_at DESC, rowid DESC LIMIT ?', (owner_id, limit))]

    def list_jobs_page(self, owner_id, limit, before, view=None):
        query = 'SELECT * FROM jobs WHERE owner_id=? AND deleted_at=0'
        values = (owner_id,)
        if view == 'failed':
            query += " AND status='failed'"
        elif view == 'creations':
            query += " AND status!='failed'"
        if before is not None:
            query += ' AND (created_at, job_id) < (?, ?)'
            values += before
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute(query + ' ORDER BY created_at DESC, job_id DESC LIMIT ?', (*values, limit))]

    def update_status(self, job_id, status):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('UPDATE jobs SET status = ? WHERE job_id = ?', (status, job_id))

    def mark_deleted(self, job_id, owner_id):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT status FROM jobs WHERE job_id=? AND owner_id=? AND deleted_at=0', (job_id, owner_id)).fetchone()
            if row is None:
                return False
            if row[0] in ('received', 'queued', 'processing'):
                raise ValueError('Wait for this request to finish before deleting it.')
            conn.execute('UPDATE jobs SET deleted_at=? WHERE job_id=?', (int(time.time()), job_id))
            return True

    def expire_before(self, cutoff):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE jobs SET deleted_at=? WHERE deleted_at=0 AND submitted_at>0 AND submitted_at<? AND status NOT IN ('received','queued','processing')", (int(time.time()), cutoff))

    def purge_candidates(self):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute('SELECT * FROM jobs WHERE deleted_at>0 AND purged_at=0 LIMIT 20')]

    def source_in_use(self, location):
        with closing(sqlite3.connect(self.path)) as conn:
            # A WhatsApp chat keeps its photo for "Try again" until the seller moves on.
            return bool(conn.execute(
                'SELECT 1 FROM jobs WHERE image_path=? AND deleted_at=0 UNION ALL SELECT 1 FROM mock_sessions WHERE image_path=? '
                'UNION ALL SELECT 1 FROM whatsapp_conversations WHERE image_path=? LIMIT 1',
                (location, location, location)).fetchone())

    def mark_purged(self, job_id):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE jobs SET purged_at=?, image_path='', filename='', preferences_json='{}' WHERE job_id=? AND deleted_at>0", (int(time.time()), job_id))

    def get_profile(self, uid, name):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('INSERT OR IGNORE INTO users (uid, name) VALUES (?, ?)', (uid, name))
            conn.row_factory = sqlite3.Row
            return dict(conn.execute('SELECT * FROM users WHERE uid = ?', (uid,)).fetchone())

    def save_profile(self, uid, name, business, *, city=None, studio_role=None, age_range=None):
        values = {'name': name, 'business': business, 'name_confirmed': 1}
        values.update({key: value for key, value in {'city': city, 'studio_role': studio_role, 'age_range': age_range}.items() if value is not None})
        columns = ','.join(values)
        placeholders = ','.join('?' for _ in values)
        updates = ','.join(f'{key}=excluded.{key}' for key in values)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(f'INSERT INTO users (uid,{columns}) VALUES (?,{placeholders}) ON CONFLICT(uid) DO UPDATE SET {updates}',
                         (uid, *values.values()))

    def reconcile_onboarding(self, uid, email_key, phone_verified, phone_key=None):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            return claim_onboarding_credits(conn, uid, email_key, phone_verified, phone_key)

    def swap_profile_avatar(self, uid, version):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            previous = conn.execute('SELECT avatar_version FROM users WHERE uid=?', (uid,)).fetchone()[0]
            conn.execute('UPDATE users SET avatar_version=? WHERE uid=?', (version, uid))
            return previous

    def create_session(self, session):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("INSERT INTO mock_sessions (session_id, status, answers_json, owner_id) VALUES (?, 'awaiting_photo', '{}', ?)", (session['session_id'], session['owner_id']))

    def get_session(self, session_id, owner_id):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute('SELECT * FROM mock_sessions WHERE session_id = ? AND owner_id = ?', (session_id, owner_id)).fetchone()
        return dict(row) if row else None

    def update_session(self, session_id, owner_id, values):
        assignments = ', '.join(f'{key} = ?' for key in values)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(f'UPDATE mock_sessions SET {assignments} WHERE session_id = ? AND owner_id = ?', (*values.values(), session_id, owner_id))


def get_repository(path=Path('jobs.db')):
    backend = os.getenv('DATA_BACKEND', 'sqlite').strip().lower()
    if backend == 'supabase':
        return SupabaseRepository()
    if backend != 'sqlite':
        raise ValueError('DATA_BACKEND must be sqlite or supabase.')
    return SQLiteRepository(path)
