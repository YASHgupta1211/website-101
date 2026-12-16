"""Mock Premium subscription: local SQLite only, owner-scoped, gates first shop setup."""
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import httpx

BASE_ENV = {'DATA_BACKEND': 'sqlite', 'APP_ENV': 'development', 'ADMIN_UIDS': '', 'CATALOG_MODE': 'public',
            'PUBLIC_WEB_ORIGIN': 'http://localhost:5173', 'PILOT_EMAIL_ONLY': '0', 'PILOT_ALLOWED_UIDS': '',
            'STUDIO_PHONE_VERIFICATION_ENABLED': '0', 'PREMIUM_MONTHLY_PRICE': '', 'PREMIUM_TEST_ON_TEMPORARY_SHARE': '', 'RENDER': ''}


class PremiumSubscriptionTests(unittest.IsolatedAsyncioTestCase):
    mode = 'mock'

    async def asyncSetUp(self):
        from app import main, worker
        from app.auth import AuthUser, require_user
        self.main, self.AuthUser = main, AuthUser
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.patches = [patch.dict(os.environ, {**BASE_ENV, 'PREMIUM_SUBSCRIPTION_MODE': self.mode}),
                        patch.object(main, 'DB_PATH', root / 'jobs.db'), patch.object(main, 'UPLOAD_DIR', root / 'uploads'),
                        patch.object(main, 'GENERATED_DIR', root / 'generated'), patch.object(worker, 'GENERATED_DIR', root / 'generated')]
        for item in self.patches:
            item.start()
        main.init_db()
        self.user = self.owner('alice')
        main.app.dependency_overrides[require_user] = lambda: self.user
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='http://test')

    async def asyncTearDown(self):
        await self.client.aclose()
        self.main.app.dependency_overrides.clear()
        for item in reversed(self.patches):
            item.stop()
        self.directory.cleanup()

    def owner(self, uid):
        return self.AuthUser(uid=uid, phone='+9199999' + str(sum(map(ord, uid))).zfill(5),
                             email=uid + '@example.invalid', email_verified=True, providers=('google.com', 'phone'))

    async def setup_shop(self, published=False):
        return await self.client.put('/suite/owner/shop', json={'name': 'Alice Jewels', 'published': published, 'lead_consent': True})


class MockModeTests(PremiumSubscriptionTests):
    async def test_shop_setup_requires_subscription_then_publishes_without_entitlement(self):
        state = (await self.client.get('/suite/subscription')).json()
        self.assertEqual((state['mode'], state['active_until']), ('mock', None))
        self.assertEqual((await self.setup_shop()).status_code, 403)

        before = time.time()
        response = await self.client.post('/suite/subscription/mock')
        self.assertEqual(response.status_code, 200, response.text)
        expires = (await self.client.get('/suite/subscription')).json()['active_until']
        self.assertAlmostEqual(expires - before, 30 * 86400, delta=60)
        await self.client.post('/suite/subscription/mock')
        self.assertEqual((await self.client.get('/suite/subscription')).json()['active_until'], expires)

        self.assertEqual((await self.setup_shop()).status_code, 200)
        self.assertEqual((await self.setup_shop(published=True)).status_code, 200)
        account = (await self.client.get('/suite/account')).json()
        self.assertEqual(account['subscription_until'], expires)
        self.assertEqual(account['premium_expires_at'], expires)
        self.assertTrue(account['shop']['published'])

    async def test_subscription_is_per_owner_and_expired_one_does_not_count(self):
        await self.client.post('/suite/subscription/mock')
        self.user = self.owner('bob')
        self.assertIsNone((await self.client.get('/suite/subscription')).json()['active_until'])
        self.assertEqual((await self.setup_shop()).status_code, 403)
        with closing(sqlite3.connect(self.main.DB_PATH)) as conn, conn:
            conn.execute("INSERT INTO owner_subscriptions VALUES ('bob', ?, 'mock')", (int(time.time()) - 10,))
        self.assertEqual((await self.setup_shop()).status_code, 403)
        await self.client.post('/suite/subscription/mock')
        self.assertEqual((await self.setup_shop()).status_code, 200)

    async def test_local_guest_cannot_start_subscription(self):
        self.user = self.AuthUser(uid='guest', local_guest=True)
        self.assertEqual((await self.client.post('/suite/subscription/mock')).status_code, 403)

    async def test_mock_is_refused_on_cloud_or_production(self):
        for values in [{'DATA_BACKEND': 'supabase'}, {'APP_ENV': 'production'}]:
            with patch.dict(os.environ, values):
                from app.suite_store import premium_subscription_mode
                self.assertEqual(premium_subscription_mode(), 'off')

    async def test_share_flag_allows_cloud_mock_but_never_on_render(self):
        from app.suite_store import premium_subscription_mode
        cloud = {'DATA_BACKEND': 'supabase', 'APP_ENV': 'production', 'PREMIUM_TEST_ON_TEMPORARY_SHARE': '1', 'RENDER': ''}
        with patch.dict(os.environ, cloud):
            self.assertEqual(premium_subscription_mode(), 'mock')
        with patch.dict(os.environ, {**cloud, 'RENDER': 'true'}):
            self.assertEqual(premium_subscription_mode(), 'off')

    def test_cloud_subscription_is_owner_scoped_and_idempotent(self):
        from app.suite_store import SuiteStore

        class FakeAPI:
            def __init__(self):
                self.table = {}
            def rows(self, table, params):
                assert table == 'owner_subscriptions'
                owner = params['owner_id'].removeprefix('eq.')
                return [self.table[owner]] if owner in self.table else []
            def insert(self, table, values, conflict=None, ignore=False):
                assert table == 'owner_subscriptions' and conflict == 'owner_id' and values['source'] == 'test'
                self.table[values['owner_id']] = {'expires_at': values['expires_at']}

        with patch.dict(os.environ, {'DATA_BACKEND': 'supabase', 'APP_ENV': 'production', 'PREMIUM_TEST_ON_TEMPORARY_SHARE': '1', 'RENDER': ''}), \
                patch('app.suite_store.SupabaseAPI', FakeAPI):
            store = SuiteStore(self.main.DB_PATH)
            first = store.start_test_subscription('alice')
            self.assertAlmostEqual(first - time.time(), 30 * 86400, delta=60)
            self.assertEqual(store.start_test_subscription('alice'), first)
            self.assertIsNone(store.subscription_expiry('bob'))
            store.api.table['bob'] = {'expires_at': int(time.time()) - 5}
            self.assertGreater(store.start_test_subscription('bob'), time.time())

    def test_deployment_rejects_unsafe_subscription_config(self):
        from app.job_policy import validate_deployment
        for values in [{'PREMIUM_SUBSCRIPTION_MODE': 'free'}, {'DATA_BACKEND': 'supabase'}, {'APP_ENV': 'production'},
                       {'PREMIUM_TEST_ON_TEMPORARY_SHARE': '1', 'PREMIUM_SUBSCRIPTION_MODE': 'off'},
                       {'PREMIUM_TEST_ON_TEMPORARY_SHARE': '1', 'RENDER': 'true'}]:
            with patch.dict(os.environ, values), self.assertRaises(ValueError):
                validate_deployment()
        with patch.dict(os.environ, {'DATA_BACKEND': 'supabase', 'PREMIUM_TEST_ON_TEMPORARY_SHARE': '1', 'RENDER': ''}):
            validate_deployment()


class OffModeTests(PremiumSubscriptionTests):
    mode = 'off'

    async def test_off_mode_keeps_existing_setup_and_hides_mock(self):
        self.assertEqual((await self.client.get('/suite/subscription')).json()['mode'], 'off')
        self.assertEqual((await self.client.post('/suite/subscription/mock')).status_code, 404)
        self.assertEqual((await self.setup_shop()).status_code, 200)
        self.assertEqual((await self.setup_shop(published=True)).status_code, 403)


if __name__ == '__main__':
    unittest.main()
