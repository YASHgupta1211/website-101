"""Demo access cannot weaken production identity or touch cloud data."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx


class SharedDemoTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        previous = Path.cwd()
        try:
            os.chdir(root)
            from app import main, worker, shared_demo, auth
        finally:
            os.chdir(previous)
        self.main, self.demo, self.auth = main, shared_demo, auth
        self.patches = [
            patch.dict(os.environ, {'APP_ENV': 'shared_demo', 'PUBLIC_DEMO_MODE': '1',
                'PUBLIC_DEMO_SCOPE': 'test-scope', 'PUBLIC_WEB_ORIGIN': 'https://demo.example',
                'DATA_BACKEND': 'sqlite', 'GENERATION_MODE': 'mock', 'OPENAI_API_KEY': '',
                'SUPABASE_SECRET_KEY': '', 'ADMIN_UIDS': '', 'FIREBASE_AUTH_EMULATOR_HOST': '',
                'JOB_EXECUTOR': 'inline'}),
            patch.object(main, 'DB_PATH', root / 'jobs.db'),
            patch.object(worker, 'DB_PATH', root / 'jobs.db'),
            patch.object(main, 'UPLOAD_DIR', root / 'uploads'),
            patch.object(main, 'GENERATED_DIR', root / 'generated'),
            patch.object(shared_demo, '_issued', 0),
        ]
        for item in self.patches:
            item.start()
        main.init_db()
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='https://demo.example')

    async def asyncTearDown(self):
        self.main.app.dependency_overrides.clear()
        await self.client.aclose()
        for item in reversed(self.patches):
            item.stop()
        self.directory.cleanup()

    async def test_demo_endpoint_disabled_in_production(self):
        with patch.dict(os.environ, {'APP_ENV': 'production'}):
            response = await self.client.post('/demo/session')
        self.assertEqual(response.status_code, 404)

    async def test_wrong_origin_cannot_create_account(self):
        with patch.object(self.demo, 'validate_demo'):
            response = await self.client.post('/demo/session', headers={'Origin': 'https://other.example'})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.demo._issued, 0)

    async def test_session_limit_precedes_firebase_calls(self):
        with patch.object(self.demo, 'validate_demo'), patch.object(self.demo, '_issued', 30):
            response = await self.client.post('/demo/session', headers={'Origin': 'https://demo.example'})
        self.assertEqual(response.status_code, 429)

    async def test_demo_seeds_separate_shops_wallets_and_sample(self):
        from app.persistence import get_repository
        from app.suite_store import SuiteStore
        with patch.object(self.demo, 'validate_demo'), patch.object(self.auth, 'firebase_app'), \
                patch('firebase_admin.auth.create_custom_token', return_value=b'synthetic-test-token') as mint:
            for _ in range(2):
                response = await self.client.post('/demo/session', headers={'Origin': 'https://demo.example'})
                self.assertEqual(response.status_code, 200)
                self.assertIn('no-store', response.headers['cache-control'])
        owners = [call.args[0] for call in mint.call_args_list]
        self.assertNotEqual(*owners)
        for uid in owners:
            repository = get_repository(self.main.DB_PATH)
            self.assertEqual(repository.get_wallet(uid)['balance'], 10)
            self.assertEqual(len(SuiteStore(self.main.DB_PATH).rows('shops', owner_id=uid)), 1)
            samples = repository.list_jobs(uid, 12)
            self.assertEqual(len(samples), 1)
            self.assertEqual(samples[0]['status'], 'completed')
            self.assertIn('sample image', samples[0]['filename'].lower())
            self.assertTrue(Path(self.main.GENERATED_DIR / (samples[0]['job_id'] + '.png')).exists())
        self.main.app.dependency_overrides[self.auth.require_user] = lambda: self.auth.AuthUser(uid=owners[0], demo=True)
        other_job = get_repository(self.main.DB_PATH).list_jobs(owners[1], 12)[0]['job_id']
        self.assertEqual((await self.client.get('/jobs/' + other_job + '/result')).status_code, 404)
        self.assertEqual((await self.client.post('/suite/owner/products', json={
            'job_id': other_job, 'name': 'Other visitor', 'category': 'Ring', 'published': True,
        })).status_code, 422)

    def claims(self, **overrides):
        return {'uid': 'demo-preview-test', 'demo_scope': 'test-scope',
                'demo_until': int(time.time()) + 60, **overrides}

    def authenticate(self, claims):
        from fastapi.security import HTTPAuthorizationCredentials
        with patch.object(self.auth, 'firebase_app'), patch.object(self.auth.auth, 'verify_id_token', return_value=claims):
            return self.auth.require_user(HTTPAuthorizationCredentials(scheme='Bearer', credentials='synthetic'))

    def test_demo_signed_session_needs_no_fake_phone_or_email(self):
        user = self.authenticate(self.claims())
        self.assertTrue(user.demo)
        self.assertFalse(user.email_verified)
        self.assertEqual(user.phone, '')
        self.assertIs(self.auth.require_verified_user(user), user)

    def test_real_api_rejects_demo_claims(self):
        from fastapi import HTTPException
        with patch.dict(os.environ, {'APP_ENV': 'production'}), self.assertRaises(HTTPException) as result:
            self.authenticate(self.claims())
        self.assertEqual(result.exception.status_code, 401)

    def test_demo_rejects_other_run_expired_and_normal_accounts(self):
        from fastapi import HTTPException
        for claims in (self.claims(demo_scope='another-run'), self.claims(demo_until=1), {'uid': 'real-owner'}):
            with self.subTest(claims=claims), self.assertRaises(HTTPException) as result:
                self.authenticate(claims)
            self.assertEqual(result.exception.status_code, 401)

    def test_demo_guard_rejects_cloud_paid_and_emulator_settings(self):
        for setting in ({'DATA_BACKEND': 'supabase'}, {'GENERATION_MODE': 'real'},
                        {'OPENAI_API_KEY': 'synthetic'}, {'FIREBASE_AUTH_EMULATOR_HOST': 'localhost:9099'},
                        {'ADMIN_UIDS': 'admin'}):
            with self.subTest(setting=setting), patch.dict(os.environ, setting), self.assertRaises(ValueError):
                self.demo.validate_demo()

    def test_demo_guard_rejects_normal_backend_directory(self):
        with self.assertRaises(ValueError):
            self.demo.validate_demo()
