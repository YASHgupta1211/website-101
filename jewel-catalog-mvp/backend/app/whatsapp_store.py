"""Backend-only WhatsApp chat state: one row per phone number, plus handled message ids.

SQLite mirrors Supabase migration 019. Rows hold the seller's number so the bot can reply;
they never reach the browser.
"""
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from app.supabase_backend import SupabaseAPI

COLUMNS = ('wa_key', 'owner_id', 'phone', 'state', 'answers_json', 'image_path', 'request_id',
           'job_id', 'delivery_attempts', 'updated_at')

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS whatsapp_conversations (
    wa_key TEXT PRIMARY KEY, owner_id TEXT NOT NULL, phone TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'idle', answers_json TEXT NOT NULL DEFAULT '{}',
    image_path TEXT, request_id TEXT, job_id TEXT,
    delivery_attempts INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS whatsapp_conversations_waiting ON whatsapp_conversations(updated_at) WHERE state='generating';
CREATE INDEX IF NOT EXISTS whatsapp_conversations_image ON whatsapp_conversations(image_path);
CREATE TABLE IF NOT EXISTS whatsapp_messages (message_id TEXT PRIMARY KEY, received_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS whatsapp_messages_received ON whatsapp_messages(received_at);
"""


def whatsapp_enabled():
    """The live bot runs only with Meta credentials; without them webhooks are acknowledged and ignored."""
    return bool(os.getenv('WHATSAPP_ACCESS_TOKEN', '').strip() and os.getenv('WHATSAPP_PHONE_NUMBER_ID', '').strip())


def initialize_sqlite(path):
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(SQLITE_SCHEMA)


class SQLiteWhatsAppStore:
    def __init__(self, path):
        self.path = path

    def claim_message(self, message_id):
        """True only the first time a message id is seen."""
        with closing(sqlite3.connect(self.path)) as conn, conn:
            return conn.execute('INSERT OR IGNORE INTO whatsapp_messages(message_id,received_at) VALUES (?,?)',
                                (message_id, int(time.time()))).rowcount == 1

    def prune_messages(self, before):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('DELETE FROM whatsapp_messages WHERE received_at<?', (before,))

    def get(self, wa_key):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute('SELECT * FROM whatsapp_conversations WHERE wa_key=?', (wa_key,)).fetchone()
        return dict(row) if row else None

    def create(self, row):
        values = {**row, 'updated_at': int(time.time())}
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(f"INSERT OR IGNORE INTO whatsapp_conversations ({', '.join(values)}) "
                         f"VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))

    def update(self, wa_key, values, expect=None):
        """Apply values; with expect, only while those columns still hold the given values."""
        values = {**values, 'updated_at': int(time.time())}
        conditions = {'wa_key': wa_key, **(expect or {})}
        assignments = ', '.join(f'{key}=?' for key in values)
        where = ' AND '.join(f'{key}=?' for key in conditions)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            return conn.execute(f'UPDATE whatsapp_conversations SET {assignments} WHERE {where}',
                                (*values.values(), *conditions.values())).rowcount == 1

    def waiting(self, limit=20, stale_before=0):
        """Chats waiting for a result, plus deliveries that stopped midway before stale_before."""
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute(
                "SELECT * FROM whatsapp_conversations WHERE state='generating' "
                "OR (state='delivering' AND updated_at<?) ORDER BY updated_at LIMIT ?", (stale_before, limit))]

    def phone_owner(self, phone_key):
        with closing(sqlite3.connect(self.path)) as conn:
            row = conn.execute('SELECT owner_id FROM onboarding_phones WHERE phone_key=?', (phone_key,)).fetchone()
        return row[0] if row else None


class SupabaseWhatsAppStore:
    """Requires SQL 019. Failures raise DataStoreError; there is no fallback to SQLite."""
    def __init__(self):
        self.api = SupabaseAPI()

    def check_schema(self):
        self.api.rows('whatsapp_conversations', {'select': ','.join(COLUMNS), 'limit': '0'})
        self.api.rows('whatsapp_messages', {'select': 'message_id,received_at', 'limit': '0'})
        self.api.rows('onboarding_phones', {'select': 'phone_key,owner_id', 'limit': '0'})

    def claim_message(self, message_id):
        rows = self.api.request('POST', '/rest/v1/whatsapp_messages', params={'on_conflict': 'message_id'},
                                headers={'Prefer': 'resolution=ignore-duplicates,return=representation'},
                                json={'message_id': message_id, 'received_at': int(time.time())}).json()
        return bool(rows)

    def prune_messages(self, before):
        self.api.request('DELETE', '/rest/v1/whatsapp_messages', params={'received_at': f'lt.{before}'})

    def get(self, wa_key):
        rows = self.api.rows('whatsapp_conversations', {'select': '*', 'wa_key': f'eq.{wa_key}', 'limit': '1'})
        return rows[0] if rows else None

    def create(self, row):
        self.api.insert('whatsapp_conversations', {**row, 'updated_at': int(time.time())}, conflict='wa_key', ignore=True)

    def update(self, wa_key, values, expect=None):
        params = {'wa_key': f'eq.{wa_key}', 'select': 'wa_key',
                  **{key: f'eq.{value}' for key, value in (expect or {}).items()}}
        rows = self.api.request('PATCH', '/rest/v1/whatsapp_conversations', params=params,
                                headers={'Prefer': 'return=representation'},
                                json={**values, 'updated_at': int(time.time())}).json()
        return len(rows) == 1

    def waiting(self, limit=20, stale_before=0):
        return self.api.rows('whatsapp_conversations', {
            'select': '*', 'or': f'(state.eq.generating,and(state.eq.delivering,updated_at.lt.{int(stale_before)}))',
            'order': 'updated_at.asc', 'limit': str(limit)})

    def phone_owner(self, phone_key):
        rows = self.api.rows('onboarding_phones', {'select': 'owner_id', 'phone_key': f'eq.{phone_key}', 'limit': '1'})
        return rows[0]['owner_id'] if rows else None


def get_store(path=Path('jobs.db')):
    backend = os.getenv('DATA_BACKEND', 'sqlite').strip().lower()
    if backend == 'supabase':
        return SupabaseWhatsAppStore()
    if backend != 'sqlite':
        raise ValueError('DATA_BACKEND must be sqlite or supabase.')
    return SQLiteWhatsAppStore(path)
