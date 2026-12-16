"""Shared pacing, explicit rejection retries and credit safety without paid calls."""
import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx
from openai import RateLimitError, APITimeoutError

from app.persistence import SQLiteRepository
from app.services.provider_limits import ProviderLimits, rate_limit_delay


def rejected(code='rate_limit_exceeded', headers=None):
    return RateLimitError('private provider diagnostic', response=httpx.Response(
        429, request=httpx.Request('POST', 'https://provider.invalid/images'), headers=headers),
        body={'code': code, 'type': 'rate_limit_error' if code == 'rate_limit_exceeded' else 'insufficient_quota'})


class ProviderQueueTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.repository = SQLiteRepository(self.root / 'jobs.db')
        self.repository.initialize()
        with closing(sqlite3.connect(self.repository.path)) as conn, conn:
            conn.execute("INSERT INTO wallets(owner_id,balance) VALUES ('seller',10)")
        self.env = patch.dict(os.environ, {'DATA_BACKEND': 'sqlite', 'IMAGE_PROVIDER_CONCURRENCY': '1', 'IMAGE_PROVIDER_INTERVAL_SECONDS': '6'})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.directory.cleanup()

    def job(self, name='first', mode='real'):
        source = self.root / (name + '.png')
        source.write_bytes(b'fake-source')
        self.repository.create_job({'job_id': name, 'owner_id': 'seller', 'status': 'received',
            'image_path': str(source), 'source_ready': True, 'generation_mode': mode,
            'preferences_json': json.dumps({'model_type': 'Product only'})})
        return name

    def run_job(self, name, provider):
        from app import worker
        with patch.object(worker, 'DB_PATH', self.repository.path), \
                patch.object(worker, 'GENERATED_DIR', self.root / 'generated'), \
                patch.object(worker, 'MOCK_GENERATION', False), \
                patch.object(worker, 'generate_catalog_image', provider):
            return asyncio.run(worker.process_job(name))

    def test_concurrent_workers_admit_only_one_provider_call(self):
        names = [self.job(str(index)) for index in range(5)]
        with ThreadPoolExecutor(max_workers=5) as pool:
            claims = list(pool.map(lambda name: self.repository.claim_generation_job(name, ProviderLimits(1, 0)), names))
        self.assertEqual(sum(claim is not None for claim in claims), 1)
        self.assertEqual(sum(self.repository.get_job(name)['attempts'] for name in names), 1)

    def test_spacing_survives_repository_restart_and_mock_does_not_consume_slot(self):
        with patch('app.persistence.time.time', return_value=10000):
            first = self.repository.claim_generation_job(self.job(), ProviderLimits())
            self.repository.finish_job(first['job_id'], first['lease_token'], 'completed')
            self.job('second')
            restarted = SQLiteRepository(self.repository.path)
            self.assertIsNone(restarted.claim_generation_job('second', ProviderLimits()))
            self.assertEqual(restarted.get_job('second')['attempts'], 0)
            self.assertIsNotNone(restarted.claim_generation_job(self.job('mock', 'mock'), ProviderLimits()))
        with patch('app.persistence.time.time', return_value=10006):
            self.assertIsNotNone(restarted.claim_generation_job('second', ProviderLimits()))

    def test_429_waits_without_refunding_then_completes_with_one_charge(self):
        name = self.job()
        with patch('app.persistence.time.time', return_value=10000):
            self.run_job(name, lambda *args: (_ for _ in ()).throw(rejected(headers={'Retry-After': '40'})))
            row = self.repository.get_job(name)
            self.assertEqual((row['status'], row['available_at'], row['attempts']), ('queued', 10040, 1))
            self.assertEqual(self.repository.get_wallet('seller')['balance'], 9)
            self.assertFalse(self.run_job(name, lambda *args: self.fail('Too early')))
            self.assertIsNone(self.repository.claim_generation_job(self.job('other'), ProviderLimits()))
        def complete(source, output, preferences):
            Path(output).write_bytes(b'fake-result')
        with patch('app.persistence.time.time', return_value=10040):
            self.run_job(name, complete)
        self.assertEqual(self.repository.get_job(name)['status'], 'completed')
        self.assertEqual(self.repository.get_wallet('seller')['balance'], 8)  # two reserved outputs

    def test_repeated_rejections_refund_once_and_pause_other_jobs(self):
        name = self.job()
        for now in (10000, 10020, 10040):
            with patch('app.persistence.time.time', return_value=now):
                self.run_job(name, lambda *args: (_ for _ in ()).throw(rejected(headers={'Retry-After': '20'})))
        row = self.repository.get_job(name)
        self.assertEqual((row['status'], row['error_code'], row['attempts']), ('failed', 'PROVIDER_RATE_LIMIT_EXHAUSTED', 3))
        self.assertEqual(self.repository.get_wallet('seller')['balance'], 10)
        self.assertFalse(self.repository.retry_rate_limited_job(name, 'obsolete-token', 20, True))
        self.assertEqual(self.repository.get_wallet('seller')['balance'], 10)
        with patch('app.persistence.time.time', return_value=10045):
            self.assertIsNone(self.repository.claim_generation_job(self.job('other'), ProviderLimits()))

    def test_timeout_and_quota_never_replay(self):
        errors = [APITimeoutError(request=httpx.Request('POST', 'https://provider.invalid')), rejected('insufficient_quota')]
        for index, error in enumerate(errors):
            name = self.job('unsafe-' + str(index))
            with patch('app.persistence.time.time', return_value=10000 + index * 100):
                self.run_job(name, lambda *args: (_ for _ in ()).throw(error))
            self.assertEqual(self.repository.get_job(name)['status'], 'failed')
            self.assertEqual(self.repository.get_job(name)['attempts'], 1)
        self.assertEqual(self.repository.get_wallet('seller')['balance'], 10)

    def test_retry_header_forms_bounds_and_unknown_429(self):
        self.assertEqual(rate_limit_delay(rejected(headers={'retry-after-ms': '2500'}), 1), 3)
        with patch('app.services.provider_limits.time.time', return_value=0):
            self.assertEqual(rate_limit_delay(rejected(headers={'retry-after': 'Thu, 01 Jan 1970 00:01:00 GMT'}), 1), 60)
        self.assertIsNone(rate_limit_delay(rejected(headers={'retry-after': '7200'}), 1))
        self.assertIsNone(rate_limit_delay(rejected('unknown'), 1))
        self.assertIsNone(rate_limit_delay(rejected('credit_balance_exhausted'), 1))
        with patch('app.services.provider_limits.random.uniform', return_value=2):
            self.assertEqual(rate_limit_delay(rejected(headers={'retry-after': 'invalid'}), 2), 32)

    def test_expired_real_lease_fails_and_does_not_replay(self):
        with patch('app.persistence.time.time', return_value=10000):
            self.repository.claim_generation_job(self.job(), ProviderLimits())
        with patch('app.persistence.time.time', return_value=10200):
            self.assertIsNone(self.repository.claim_generation_job('first', ProviderLimits()))
        self.assertEqual(self.repository.get_job('first')['error_code'], 'INTERRUPTED_REAL_GENERATION')
        self.assertEqual(self.repository.get_wallet('seller')['balance'], 10)

    def test_fractional_clock_never_retries_before_retry_after(self):
        with patch('app.persistence.time.time', return_value=10000.9):
            claim = self.repository.claim_generation_job(self.job(), ProviderLimits())
            self.repository.retry_rate_limited_job('first', claim['lease_token'], 20)
        with patch('app.persistence.time.time', return_value=10020.5):
            self.assertIsNone(self.repository.claim_generation_job('first', ProviderLimits()))
        with patch('app.persistence.time.time', return_value=10021):
            self.assertIsNotNone(self.repository.claim_generation_job('first', ProviderLimits()))

    def test_zero_interval_allows_configured_parallelism_without_spending_wait_attempts(self):
        with patch('app.persistence.time.time', return_value=10000.9):
            self.assertIsNotNone(self.repository.claim_generation_job(self.job('a'), ProviderLimits(2, 0)))
            self.assertIsNotNone(self.repository.claim_generation_job(self.job('b'), ProviderLimits(2, 0)))
            self.assertIsNone(self.repository.claim_generation_job(self.job('c'), ProviderLimits(2, 0)))
        self.assertEqual(self.repository.get_job('c')['attempts'], 0)
