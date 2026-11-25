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

    def batch_jobs(self, name, count):
        return [{'job_id': f'{name}-{i}', 'status': 'received', 'owner_id': 'alice', 'image_path': 'fixture.png',
                 'generation_mode': 'real', 'source_ready': False, 'request_key': f'{name}-output-{i}',
                 'created_at': f'2026-11-25T00:00:{i:02}Z'} for i in range(count)]

    def test_bulk_credit_reservation_is_atomic_and_idempotent(self):
        jobs = self.batch_jobs('credit-batch', 3)
        saved, created = self.repository.reserve_batch(jobs, 'credit-batch-0001', 'fingerprint', self.limits)
        self.assertTrue(created)
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 7)
        _, created = self.repository.reserve_batch(jobs, 'credit-batch-0001', 'fingerprint', self.limits)
        self.assertFalse(created)
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 7)
        self.repository.activate_batch('credit-batch-0001', 'alice')
        claim = self.repository.claim_job(saved[0]['job_id'])
        self.repository.finish_job(claim['job_id'], claim['lease_token'], 'failed')
        self.repository.finish_job(claim['job_id'], claim['lease_token'], 'failed')
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 8)
        claim = self.repository.claim_job(saved[1]['job_id'])
        self.repository.finish_job(claim['job_id'], claim['lease_token'], 'completed')
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 8)

    def test_bulk_insufficient_balance_rolls_back_every_job_and_ledger_entry(self):
        jobs = self.batch_jobs('too-many', 11)
        before = self.repository.get_wallet('alice')
        with self.assertRaises(SubmissionError) as rejected:
            self.repository.reserve_batch(jobs, 'too-many-outputs01', 'fingerprint', self.limits)
        self.assertEqual(rejected.exception.code, 'INSUFFICIENT_CREDITS')
        self.assertEqual(self.repository.get_wallet('alice'), before)
        self.assertEqual(self.repository.get_batch_jobs('too-many-outputs01', 'alice'), [])

    def test_cancelling_incomplete_bulk_upload_refunds_once_and_rejects_activated(self):
        jobs = self.batch_jobs('cancel-upload', 3)
        self.repository.reserve_batch(jobs, 'cancel-upload-0001', 'fingerprint', self.limits)
        self.assertFalse(self.repository.cancel_batch_upload('cancel-upload-0001', 'bob'))
        self.assertTrue(self.repository.cancel_batch_upload('cancel-upload-0001', 'alice'))
        self.assertTrue(self.repository.cancel_batch_upload('cancel-upload-0001', 'alice'))
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 10)
        self.repository.reserve_batch(self.batch_jobs('already-ready', 2), 'already-ready-001', 'fingerprint2', self.limits)
        self.repository.activate_batch('already-ready-001', 'alice')
        self.assertFalse(self.repository.cancel_batch_upload('already-ready-001', 'alice'))
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 8)
