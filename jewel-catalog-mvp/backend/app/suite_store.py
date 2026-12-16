"""Private shop records with explicit tenant filters and atomic onboarding."""
import json
import os
import sqlite3
import time
from contextlib import closing

from fastapi import HTTPException

from app.supabase_backend import SupabaseAPI
from app.database_indexes import initialize_suite_indexes

TABLES = ('shops', 'products', 'collections', 'shop_customers', 'favourites', 'callbacks', 'owner_leads', 'legacy_owners')


def temporary_share_test_premium():
    """True only on the temporary tunnel launched with --premium-test; never on Render."""
    return os.getenv('PREMIUM_TEST_ON_TEMPORARY_SHARE') == '1' and not os.getenv('RENDER')


def premium_subscription_mode():
    """'off' keeps manual shop entitlements only; 'mock' grants free 30-day test subscriptions.

    Mock is for the local SQLite stack. With production settings or cloud storage it applies
    only on the temporary share link that sets PREMIUM_TEST_ON_TEMPORARY_SHARE=1.
    """
    mode = os.getenv('PREMIUM_SUBSCRIPTION_MODE', 'off').strip().lower()
    if mode == 'mock' and (os.getenv('APP_ENV') == 'production' or os.getenv('DATA_BACKEND', 'sqlite') != 'sqlite') \
            and not temporary_share_test_premium():
        return 'off'
    return mode if mode in ('off', 'mock') else 'off'


def initialize_suite(path):
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        first = not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='legacy_owners'").fetchone()
        for table in TABLES:
            conn.execute(f'''CREATE TABLE IF NOT EXISTS {table} (
                id TEXT PRIMARY KEY, shop_id TEXT NOT NULL, owner_id TEXT NOT NULL,
                data TEXT NOT NULL DEFAULT '{{}}', created_at INTEGER NOT NULL)''')
            conn.execute(f'CREATE INDEX IF NOT EXISTS {table}_tenant ON {table}(shop_id,owner_id)')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS shops_owner ON shops(owner_id)')
        initialize_suite_indexes(conn)
        conn.execute('CREATE TABLE IF NOT EXISTS welcome_claims(phone TEXT PRIMARY KEY, owner_id TEXT NOT NULL)')
        conn.execute('''CREATE TABLE IF NOT EXISTS shop_entitlements (
            shop_id TEXT PRIMARY KEY REFERENCES shops(id), expires_at INTEGER NOT NULL)''')
        # Account-level Premium: an owner can subscribe before creating a shop.
        conn.execute('''CREATE TABLE IF NOT EXISTS owner_subscriptions (
            owner_id TEXT PRIMARY KEY, expires_at INTEGER NOT NULL, source TEXT NOT NULL)''')
        if first:
            conn.execute("INSERT OR IGNORE INTO legacy_owners SELECT owner_id, '', owner_id, '{}', ? FROM wallets WHERE owner_id IN (SELECT owner_id FROM wallet_entries WHERE kind='welcome')", (int(time.time()),))


class SuiteStore:
    def __init__(self, path):
        self.path = path
        self.cloud = os.getenv('DATA_BACKEND', 'sqlite') == 'supabase'
        self.api = SupabaseAPI() if self.cloud else None

    def rows(self, table, **filters):
        assert table in TABLES
        assert all(key in ('id', 'shop_id', 'owner_id') for key in filters)
        if self.cloud:
            result = []
            while True:
                chunk = self.api.rows(table, {'select': '*', **{key: 'eq.' + value for key, value in filters.items()}, 'order': 'created_at.asc,id.asc', 'limit': '500', 'offset': str(len(result))})
                result.extend(chunk)
                if len(chunk) < 500:
                    break
        else:
            query = f'SELECT * FROM {table}' + (' WHERE ' + ' AND '.join(key + '=?' for key in filters) if filters else '')
            with closing(sqlite3.connect(self.path)) as conn:
                conn.row_factory = sqlite3.Row
                result = [dict(row) for row in conn.execute(query + ' ORDER BY created_at,id', tuple(filters.values()))]
        return [{**row, 'data': json.loads(row['data']) if isinstance(row['data'], str) else row['data']} for row in result]

    def put(self, table, record, ignore=False):
        assert table in TABLES
        record = {**record, 'data': json.dumps(record['data']), 'created_at': record.get('created_at', int(time.time()))}
        if self.cloud:
            self.api.insert(table, record, conflict='id', ignore=ignore)
        else:
            with closing(sqlite3.connect(self.path)) as conn, conn:
                self._put(conn, table, record, ignore)

    @staticmethod
    def _put(conn, table, record, ignore=False):
        conn.execute(f"INSERT INTO {table}(id,shop_id,owner_id,data,created_at) VALUES (?,?,?,?,?) ON CONFLICT(id) DO " + ('NOTHING' if ignore else 'UPDATE SET data=excluded.data'), tuple(record[k] for k in ('id','shop_id','owner_id','data','created_at')))

    def remove(self, table, **filters):
        assert table in TABLES and filters
        assert all(key in ('id', 'shop_id', 'owner_id') for key in filters)
        if self.cloud:
            self.api.request('DELETE', '/rest/v1/' + table, params={key:'eq.'+value for key,value in filters.items()})
        else:
            with closing(sqlite3.connect(self.path)) as conn, conn:
                conn.execute(f'DELETE FROM {table} WHERE ' + ' AND '.join(key+'=?' for key in filters), tuple(filters.values()))

    def premium_expiry(self, shop_id, owner_id=None):
        if self.cloud:
            rows = self.api.rows('shop_entitlements', {'shop_id': 'eq.' + shop_id, 'select': 'expires_at'})
            shop_expiry = rows[0]['expires_at'] if rows else None
        else:
            with closing(sqlite3.connect(self.path)) as conn:
                row = conn.execute('SELECT expires_at FROM shop_entitlements WHERE shop_id=?', (shop_id,)).fetchone()
                shop_expiry = row[0] if row else None
        expiries = [value for value in (shop_expiry, self.subscription_expiry(owner_id) if owner_id else None) if value]
        return max(expiries) if expiries else None

    def subscription_expiry(self, owner_id):
        # Off mode reads nothing, so deployments without SQL 018 are unaffected.
        if premium_subscription_mode() == 'off':
            return None
        if self.cloud:
            rows = self.api.rows('owner_subscriptions', {'owner_id': 'eq.' + owner_id, 'select': 'expires_at'})
            return rows[0]['expires_at'] if rows else None
        with closing(sqlite3.connect(self.path)) as conn:
            row = conn.execute('SELECT expires_at FROM owner_subscriptions WHERE owner_id=?', (owner_id,)).fetchone()
            return row[0] if row else None

    def start_test_subscription(self, owner_id, days=30):
        """Free test subscription for the signed-in owner; idempotent while active. Grants no credits."""
        if premium_subscription_mode() != 'mock':
            raise HTTPException(404, 'Premium subscriptions are not available yet.')
        now = int(time.time())
        if self.cloud:
            current = self.subscription_expiry(owner_id)
            if current and current > now:
                return current
            expires = now + days * 86400
            self.api.insert('owner_subscriptions', {'owner_id': owner_id, 'expires_at': expires, 'source': 'test'}, conflict='owner_id')
            return expires
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT expires_at FROM owner_subscriptions WHERE owner_id=?', (owner_id,)).fetchone()
            if row and row[0] > now:
                return row[0]
            expires = now + days * 86400
            conn.execute('''INSERT INTO owner_subscriptions(owner_id, expires_at, source) VALUES (?,?,'test')
                ON CONFLICT(owner_id) DO UPDATE SET expires_at=excluded.expires_at, source=excluded.source''', (owner_id, expires))
            return expires

    def save_shop(self, shop, lead):
        if self.cloud:
            self.api.request('POST', '/rest/v1/rpc/suite_save_shop', json={
                'p_shop': {**shop, 'data': json.dumps(shop['data'])},
                'p_lead': {**lead, 'data': json.dumps(lead['data'])}})
            return
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            for table, record in (('shops',shop),('owner_leads',lead)):
                self._put(conn,table,{**record,'data':json.dumps(record['data'])})

    def update_shop(self, shop_id, owner_id, changes):
        """Apply changes to the latest shop data, including concurrent independent edits."""
        if self.cloud:
            filters = {'id': 'eq.' + shop_id, 'owner_id': 'eq.' + owner_id}
            for _ in range(3):
                rows = self.api.rows('shops', {**filters, 'select': 'data'})
                if not rows:
                    break
                original = rows[0]['data']
                data = json.loads(original)
                data.update(changes(data))
                updated = self.api.request(
                    'PATCH', '/rest/v1/shops', params={**filters, 'data': 'eq.' + original, 'select': 'id'},
                    headers={'Prefer': 'return=representation'}, json={'data': json.dumps(data)},
                ).json()
                if updated:
                    return {'id': shop_id, **data}
        else:
            with closing(sqlite3.connect(self.path)) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                row = conn.execute('SELECT data FROM shops WHERE id=? AND owner_id=?', (shop_id, owner_id)).fetchone()
                if row:
                    data = json.loads(row[0])
                    data.update(changes(data))
                    conn.execute('UPDATE shops SET data=? WHERE id=? AND owner_id=?',
                                 (json.dumps(data), shop_id, owner_id))
                    return {'id': shop_id, **data}
        raise HTTPException(409, 'The shop changed while you were saving. Please try again.')

    def callback(self, record):
        if self.cloud:
            return self.api.request('POST','/rest/v1/rpc/suite_callback',json={'p_record':{**record,'data':json.dumps(record['data'])}}).json()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            if conn.execute('SELECT 1 FROM callbacks WHERE id=?',(record['id'],)).fetchone():
                return {'limited': False}
            count = conn.execute('SELECT count(*) FROM callbacks WHERE shop_id=? AND owner_id=? AND created_at>?',(record['shop_id'],record['owner_id'],int(time.time())-86400)).fetchone()[0]
            if count >= 5:
                return {'limited': True}
            self._put(conn,'callbacks',{**record,'data':json.dumps(record['data'])})
        return {'limited': False}
