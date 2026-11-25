"""Private shop records with explicit tenant filters and atomic onboarding."""
import json
import os
import sqlite3
import time
from contextlib import closing

from app.supabase_backend import SupabaseAPI
from app.database_indexes import initialize_suite_indexes

TABLES = ('shops', 'products', 'collections', 'shop_customers', 'favourites', 'callbacks', 'owner_leads', 'legacy_owners')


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

    def onboard(self, shop, lead, phone):
        if self.cloud:
            return self.api.request('POST', '/rest/v1/rpc/suite_onboard', json={'p_shop':{**shop,'data':json.dumps(shop['data'])},'p_lead':{**lead,'data':json.dumps(lead['data'])},'p_phone':phone}).json()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            claim = conn.execute('SELECT owner_id FROM welcome_claims WHERE phone=?', (phone,)).fetchone()
            if claim and claim[0] != shop['owner_id']:
                return {'conflict': True}
            conn.execute('INSERT OR IGNORE INTO welcome_claims VALUES (?,?)', (phone,shop['owner_id']))
            conn.execute('INSERT OR IGNORE INTO wallets(owner_id,balance) VALUES (?,0)', (shop['owner_id'],))
            exists = conn.execute("SELECT 1 FROM wallet_entries WHERE owner_id=? AND kind='welcome'", (shop['owner_id'],)).fetchone()
            if not exists:
                conn.execute('UPDATE wallets SET balance=balance+10 WHERE owner_id=?', (shop['owner_id'],))
                conn.execute("INSERT INTO wallet_entries(entry_id,owner_id,amount,kind) VALUES (?, ?,10,'welcome')", ('welcome:'+shop['owner_id'],shop['owner_id']))
            for table, record in (('shops',shop),('owner_leads',lead)):
                self._put(conn,table,{**record,'data':json.dumps(record['data'])})
        return {'conflict': False}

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
