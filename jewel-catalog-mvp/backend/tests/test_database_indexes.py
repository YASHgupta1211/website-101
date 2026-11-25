"""Query-plan and migration checks on isolated, representative SQLite data."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app.job_policy import PilotLimits, SubmissionError, check_submission
from app.persistence import SQLiteRepository
from app.suite_store import SuiteStore


class DatabaseIndexTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / 'jobs.db'
        self.repository = SQLiteRepository(self.path)
        self.repository.initialize()
        self.env = patch.dict(os.environ, {'DATA_BACKEND': 'sqlite'})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.directory.cleanup)

    def seed(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.executemany('INSERT INTO jobs(job_id,status,image_path,owner_id,submitted_at,deleted_at) VALUES (?,?,?,?,?,?)',
                [(f'history-{i}', 'completed', 'fixture.png', f'owner-{i % 20}', 1600000000 + i, int(i < 1000)) for i in range(3000)])
            conn.executemany("INSERT INTO jobs(job_id,status,image_path,owner_id,submitted_at) VALUES (?,'received','fixture.png','queue-owner',?)",
                             [(f'pending-{i}', 1700000000 + i) for i in range(5)])
            conn.execute("INSERT INTO jobs(job_id,status,image_path,generation_mode,lease_until) VALUES ('interrupted','processing','fixture.png','real',0)")
            conn.execute("INSERT INTO jobs(job_id,status,image_path,source_ready,submitted_at) VALUES ('upload','received','fixture.png',0,1)")
            for table in ('products', 'collections', 'shop_customers', 'callbacks'):
                conn.executemany(f'INSERT INTO {table}(id,shop_id,owner_id,created_at) VALUES (?,?,?,?)',
                    [(f'row-{i}', f'shop-{i % 20}', f'customer-{i % 7}', i) for i in range(1000)])
            conn.execute('ANALYZE')

    def capture(self, action):
        statements = []
        connect = sqlite3.connect
        def traced(*args, **kwargs):
            connection = connect(*args, **kwargs)
            connection.set_trace_callback(statements.append)
            return connection
        with patch('app.persistence.sqlite3.connect', side_effect=traced):
            action()
        return statements

    def assert_plan(self, statement, index, *, no_sort=False):
        with closing(sqlite3.connect(self.path)) as conn:
            plan = ' | '.join(row[3] for row in conn.execute('EXPLAIN QUERY PLAN ' + statement))
        self.assertIn(index, plan, plan)
        if no_sort:
            self.assertNotIn('TEMP B-TREE', plan, plan)

    def test_worker_uses_active_queue_and_lease_recovery_indexes(self):
        self.seed()
        statements = self.capture(self.repository.claim_job)
        candidate = next(sql for sql in statements if sql.startswith('SELECT * FROM jobs WHERE deleted_at'))
        real = next(sql for sql in statements if 'INTERRUPTED_REAL_GENERATION' in sql)
        upload = next(sql for sql in statements if 'UPLOAD_INTERRUPTED' in sql)
        self.assert_plan(candidate, 'jobs_claim_queue', no_sort=True)
        self.assert_plan(real, 'jobs_expired_real')
        self.assert_plan(upload, 'jobs_incomplete_upload')

    def test_history_uses_live_owner_index_without_sorting(self):
        self.seed()
        statements = self.capture(lambda: self.repository.list_jobs('owner-3', 12))
        self.assert_plan(statements[0], 'jobs_owner_history', no_sort=True)
        history = self.repository.list_jobs('owner-3', 12)
        self.assertEqual(history[0]['job_id'], 'history-2983')
        self.assertTrue(all(row['owner_id'] == 'owner-3' and row['deleted_at'] == 0 for row in history))

    def test_reservation_uses_count_and_cooldown_indexes(self):
        self.seed()
        limits = PilotLimits(daily_user=10000, daily_global=10000, interval_seconds=15, active_user=10)
        statements = self.capture(lambda: self.repository.reserve_job({
            'job_id': 'new-reservation', 'owner_id': 'fresh-owner', 'status': 'received',
            'image_path': 'fixture.png', 'source_ready': False}, limits))
        self.assertFalse(any('SELECT owner_id, status, submitted_at FROM jobs' in sql for sql in statements))
        counts = [sql for sql in statements if sql.startswith('SELECT count(*) FROM jobs')]
        self.assert_plan(counts[0], 'jobs_owner_submitted')
        self.assert_plan(counts[1], 'jobs_submitted')
        self.assert_plan(next(sql for sql in statements if sql.startswith('SELECT count(DISTINCT')), 'jobs_owner_active')
        cooldown = next(sql for sql in statements if sql.startswith('SELECT 1 FROM jobs WHERE owner_id'))
        self.assert_plan(cooldown, 'jobs_owner_submitted')

    def test_shop_lists_and_callback_limit_use_scoped_indexes(self):
        self.seed()
        store = SuiteStore(self.path)
        for table in ('products', 'collections', 'shop_customers', 'callbacks'):
            statements = self.capture(lambda: store.rows(table, shop_id='shop-3'))
            self.assert_plan(statements[0], table + '_shop_order', no_sort=True)
        statements = self.capture(lambda: store.callback({'id': 'new-callback', 'shop_id': 'shop-3',
            'owner_id': 'customer-3', 'data': {}, 'created_at': 1}))
        count = next(sql for sql in statements if sql.startswith('SELECT count(*) FROM callbacks'))
        self.assert_plan(count, 'callbacks_customer_order')

    def test_indexed_submission_checks_preserve_limits_boundaries_and_error_order(self):
        now = 1800000000
        today = now - now % 86400
        rows = [
            {'job_id': 'old-active', 'owner_id': 'a', 'status': 'processing', 'submitted_at': today - 1},
            {'job_id': 'deleted', 'owner_id': 'a', 'status': 'completed', 'submitted_at': now - 15, 'deleted_at': 1},
            {'job_id': 'other', 'owner_id': 'b', 'status': 'failed', 'submitted_at': now - 1},
            {'job_id': 'anonymous', 'owner_id': None, 'status': 'completed', 'submitted_at': today},
        ]
        for row in rows:
            self.repository.create_job({'image_path': 'fixture.png', **row})
        limits = [PilotLimits(1, 1, 16, 1), PilotLimits(2, 1, 16, 1),
                  PilotLimits(0, 0, 16, 1), PilotLimits(0, 0, 15, 1),
                  PilotLimits(0, 0, 15, 2), PilotLimits(0, 0, 0, 2)]
        for limit in limits:
            with self.subTest(limit=limit), closing(sqlite3.connect(self.path)) as conn:
                def outcome(action):
                    try:
                        action()
                    except SubmissionError as error:
                        return error.code
                    return None
                self.assertEqual(outcome(lambda: self.repository._check_submission(conn, 'a', now, limit)),
                                 outcome(lambda: check_submission(rows, 'a', now, limit)))

    def test_legacy_upgrade_and_repeated_startup_preserve_data(self):
        legacy = Path(self.directory.name) / 'legacy.db'
        with closing(sqlite3.connect(legacy)) as conn, conn:
            conn.execute('CREATE TABLE jobs(job_id TEXT PRIMARY KEY,status TEXT NOT NULL,image_path TEXT NOT NULL)')
            conn.execute("INSERT INTO jobs VALUES ('legacy','completed','keep-this.png')")
        repository = SQLiteRepository(legacy)
        repository.initialize()
        before = repository.get_job('legacy')
        repository.initialize()
        self.assertEqual(repository.get_job('legacy'), before)
        self.assertIsNone(before['owner_id'])
        self.assertEqual(before['image_path'], 'keep-this.png')
        with closing(sqlite3.connect(legacy)) as conn:
            indexes = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        self.assertTrue({'jobs_claim_queue', 'jobs_owner_history', 'products_shop_order', 'callbacks_customer_order'} <= indexes)
