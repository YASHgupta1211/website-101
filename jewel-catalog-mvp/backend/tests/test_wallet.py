"""Atomic SQLite credits: no provider calls and no development data."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from app.job_policy import PilotLimits, SubmissionError
from app.persistence import SQLiteRepository


class WalletTests(unittest.TestCase):
    def setUp(self):
        import os
        self.environment = patch.dict(os.environ, {'DATA_BACKEND': 'sqlite'})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.repository = SQLiteRepository(Path(self.directory.name) / 'wallet.db')
        self.repository.initialize()
        from app.suite_store import SuiteStore
        for uid, phone in (('alice','+919999999991'),('bob','+919999999992')):
            record={'id':uid,'shop_id':uid,'owner_id':uid,'data':{'slug':uid},'created_at':1}
            SuiteStore(self.repository.path).onboard(record,record,phone)
        self.limits = PilotLimits(0, 0, 0, 100)

    def tearDown(self):
        self.directory.cleanup()

    def reserve(self, index, mode='real'):
        return self.repository.reserve_job({
            'job_id': f'wallet-{index}', 'owner_id': 'alice', 'status': 'received',
            'image_path': 'synthetic.png', 'preferences_json': '{}',
            'generation_mode': mode, 'request_key': f'wallet-key-{index}',
            'request_hash': 'same-request', 'source_ready': True,
        }, self.limits)

    def test_welcome_bonus_is_once_and_account_scoped(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.repository.get_wallet('alice'), range(12)))
        self.assertTrue(all(wallet['balance'] == 10 and len(wallet['entries']) == 1 for wallet in results))
        self.reserve(1)
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 9)
        self.assertEqual(self.repository.get_wallet('bob')['balance'], 10)
        self.repository.initialize()
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 9)

    def test_concurrent_requests_cannot_overdraw(self):
        def attempt(index):
            try:
                self.reserve(index)
                return True
            except SubmissionError as error:
                self.assertEqual(error.code, 'INSUFFICIENT_CREDITS')
                return False
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(attempt, range(15)))
        self.assertEqual(sum(results), 10)
        wallet = self.repository.get_wallet('alice')
        self.assertEqual(wallet['balance'], 0)
        self.assertEqual(sum(entry['amount'] for entry in wallet['entries']), 0)

    def test_idempotence_failure_retry_completion_and_deletion(self):
        self.reserve(1)
        _, created = self.reserve(1)
        self.assertFalse(created)
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 9)
        claim = self.repository.claim_job('wallet-1')
        self.repository.retry_job('wallet-1', claim['lease_token'], 0)
        claim = self.repository.claim_job('wallet-1')
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 9)
        self.assertFalse(self.repository.finish_job('wallet-1', 'stale', 'failed'))
        self.assertTrue(self.repository.finish_job('wallet-1', claim['lease_token'], 'failed'))
        self.assertFalse(self.repository.finish_job('wallet-1', claim['lease_token'], 'failed'))
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 10)
        self.reserve(2)
        claim = self.repository.claim_job('wallet-2')
        self.repository.finish_job('wallet-2', claim['lease_token'], 'completed')
        self.repository.mark_deleted('wallet-2', 'alice')
        self.repository.mark_purged('wallet-2')
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 9)

    def test_mock_is_free_and_interrupted_real_refunds(self):
        self.reserve(1, 'mock')
        claim = self.repository.claim_job('wallet-1')
        self.repository.finish_job('wallet-1', claim['lease_token'], 'mock_completed')
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 10)
        self.reserve(2)
        self.repository.claim_job('wallet-2', lease_seconds=-2)
        self.repository.claim_job('wallet-2')
        self.assertEqual(self.repository.get_job('wallet-2')['status'], 'failed')
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 10)
