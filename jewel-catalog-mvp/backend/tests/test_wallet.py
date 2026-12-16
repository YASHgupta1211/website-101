"""Atomic SQLite credits: no provider calls and no development data."""
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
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
        # Existing ten-credit grants must keep their value after the rollout.
        with closing(sqlite3.connect(self.repository.path)) as conn, conn:
            for uid in ('alice', 'bob'):
                conn.execute('INSERT INTO wallets(owner_id,balance) VALUES (?,10)', (uid,))
                conn.execute("INSERT INTO wallet_entries(entry_id,owner_id,amount,kind) VALUES (?,?,10,'welcome')",
                             ('welcome:' + uid, uid))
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
        repository = self.repository
        with ThreadPoolExecutor(max_workers=8) as pool:
            claims = list(pool.map(lambda _: repository.reconcile_onboarding('new-seller', 'a'*64, False), range(12)))
        self.assertEqual(sorted(claim['awarded'] for claim in claims), [0]*11 + [2])
        self.assertEqual(repository.get_wallet('new-seller')['balance'], 2)
        repository.save_profile('new-seller', 'New Seller', 'New Jewellery', city='Pune', studio_role='shop_owner')
        self.assertEqual(repository.reconcile_onboarding('new-seller', 'a'*64, False)['awarded'], 0)
        with ThreadPoolExecutor(max_workers=8) as pool:
            claims = list(pool.map(lambda _: repository.reconcile_onboarding('new-seller', 'a'*64, True), range(12)))
        self.assertEqual(sorted(claim['awarded'] for claim in claims), [0]*11 + [3])
        self.assertEqual(repository.get_wallet('new-seller')['balance'], 5)
        self.assertEqual(repository.reconcile_onboarding('alice', 'b'*64, False)['awarded'], 0)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.repository.get_wallet('alice'), range(12)))
        self.assertTrue(all(wallet['balance'] == 10 and len(wallet['entries']) == 1 for wallet in results))
        self.reserve(1)
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 9)
        self.assertEqual(self.repository.get_wallet('bob')['balance'], 10)
        self.repository.initialize()
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 9)

    def test_previous_welcome_stages_are_topped_up_without_replacing_spent_credits(self):
        repository = self.repository
        previous_awards = {
            'previous-email': (('onboarding_email', 1),),
            'previous-profile': (('onboarding_email', 1), ('onboarding_profile', 2)),
            'previous-phone': (('onboarding_email', 1), ('onboarding_phone', 2)),
            'previous-complete': (('onboarding_email', 1), ('onboarding_profile', 2), ('onboarding_phone', 2)),
        }
        with closing(sqlite3.connect(repository.path)) as conn, conn:
            for uid, awards in previous_awards.items():
                conn.execute('INSERT INTO wallets(owner_id,balance) VALUES (?,0)', (uid,))
                conn.executemany('INSERT INTO wallet_entries(entry_id,owner_id,amount,kind) VALUES (?,?,?,?)',
                                 [(f'{kind}:{uid}', uid, amount, kind) for kind, amount in awards])
                conn.execute("INSERT INTO wallet_entries(entry_id,owner_id,amount,kind) VALUES (?,?,?,'image')",
                             (f'combined-spend:{uid}', uid, -sum(amount for _, amount in awards)))

        expected_topups = {'previous-email': (1, 3), 'previous-profile': (0, 2),
                           'previous-phone': (0, 2), 'previous-complete': (0, 0)}
        for uid, (before_profile, after_profile) in expected_topups.items():
            with self.subTest(uid=uid):
                email_key = uid.encode().hex().ljust(64, '0')
                initial_claim = repository.reconcile_onboarding(uid, email_key, False)
                self.assertEqual(initial_claim['awarded'], before_profile)
                self.assertEqual(initial_claim['profile_credits_remaining'], after_profile)
                repository.save_profile(uid, 'Seller', '', city='Pune', studio_role='personal')
                self.assertEqual(repository.reconcile_onboarding(uid, email_key, True)['awarded'], after_profile)
                self.assertEqual(repository.reconcile_onboarding(uid, email_key, True)['awarded'], 0)
                wallet = repository.get_wallet(uid)
                self.assertEqual(wallet['balance'], before_profile + after_profile)
                self.assertEqual(sum(entry['amount'] for entry in wallet['entries'] if entry['amount'] > 0), 5)
                for kind, amount in previous_awards[uid]:
                    self.assertIn((kind, amount), [(entry['kind'], entry['amount']) for entry in wallet['entries']])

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

    def test_studio_rejected_photo_refunds_all_seven_after_one_check(self):
        import json
        from app import worker
        from app.job_status import progress
        from app.routers.batches import BatchBrief
        from app.services.preferences import WORN_STYLES
        styles = ['Macro', 'Flat Lay', 'Studio', 'Shop Display', 'Indian Bridal', 'Modern Wear', 'Close-up']
        outputs = [dict(jewellery_type='Ring', shot_style=style, export_preset='Catalogue',
                        model_type='Male' if style in WORN_STYLES else 'Product only') for style in styles]
        brief = BatchBrief.model_validate({'photos': [{'outputs': outputs}]})
        jobs = self.batch_jobs('studio', 7)
        for job, choice in zip(jobs, brief.photos[0].outputs):
            job['preferences_json'] = json.dumps(choice.for_generation())
        self.repository.reserve_batch(jobs, 'studio-photo-001', 'fingerprint', self.limits)
        self.repository.activate_batch('studio-photo-001', 'alice')
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 3)
        with (patch.object(worker, 'get_repository', return_value=self.repository),
              patch.object(worker, 'MOCK_GENERATION', False),
              patch.object(worker, 'get_files') as storage,
              patch('app.services.recognition.inspect_photo', return_value={'decision': 'obscured'}) as inspect,
              patch.object(worker, 'generate_catalog_image') as edit):
            storage.return_value.read.return_value = b'fixture'
            def run(job):
                worker.process_saved_job(self.repository.claim_job(job['job_id']))
            with ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(run, jobs))
            inspect.assert_called_once()
            edit.assert_not_called()
        for job in self.repository.get_batch_jobs('studio-photo-001', 'alice'):
            self.assertIn('hidden or cropped', progress(job)['message'])
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 10)

    def test_interrupted_photo_check_is_resolved_once_for_sibling_shots(self):
        import json
        from app.services.recognition import source_check

        jobs = self.batch_jobs('interrupted-photo', 3)
        batch = 'interrupted-photo-001'
        self.repository.reserve_batch(jobs, batch, 'fingerprint', self.limits)
        self.repository.activate_batch(batch, 'alice')
        owner = self.repository.claim_job(jobs[0]['job_id'], lease_seconds=-2)
        marker = f"checking:{owner['job_id']}:{owner['lease_token']}"
        self.assertTrue(self.repository.change_photo_check(owner, None, marker))

        with (patch('app.services.recognition.inspect_photo') as inspect,
              patch('app.services.recognition.time.sleep') as sleep):
            for job in jobs[1:]:
                claimed = self.repository.claim_job(job['job_id'])
                outcome = source_check(self.repository, claimed, Path('fixture.png'), 'Ring')
                self.assertEqual(outcome, {'decision': 'unavailable'})
                self.repository.finish_job(claimed['job_id'], claimed['lease_token'], 'failed', 'PHOTO_UNAVAILABLE')
            inspect.assert_not_called()
            sleep.assert_not_called()
        for job in self.repository.get_batch_jobs(batch, 'alice'):
            self.assertEqual(json.loads(job['photo_check']), {'decision': 'unavailable'})
        self.assertEqual(self.repository.get_wallet('alice')['balance'], 10)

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
