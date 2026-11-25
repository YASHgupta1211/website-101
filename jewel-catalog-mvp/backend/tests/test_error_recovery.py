"""Unhandled API exceptions must be safe, uncached, and readable by allowed clients."""
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException


class ApiErrorRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app import main
        self.main = main
        self.routes = list(main.app.router.routes)

        def crash():
            raise RuntimeError('private-provider-token-and-customer-data')

        def conflict():
            raise HTTPException(409, 'Already processing')

        def validate(count: int):
            return {'count': count}

        main.app.add_api_route('/__test_error', crash)
        main.app.add_api_route('/__test_conflict', conflict)
        main.app.add_api_route('/__test_validation', validate)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='http://test')

    async def asyncTearDown(self):
        await self.client.aclose()
        self.main.app.router.routes[:] = self.routes

    async def test_unexpected_exception_is_safe_uncached_and_has_a_reference(self):
        with patch.object(self.main.logger, 'error') as logged:
            response = await self.client.get('/__test_error')
            second = await self.client.get('/__test_error')
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.headers['cache-control'], 'private, no-store')
        self.assertRegex(response.json()['error_reference'], '^[a-f0-9]{12}$')
        self.assertNotEqual(response.json()['error_reference'], second.json()['error_reference'])
        self.assertNotIn('private-provider-token', response.text)
        self.assertNotIn('private-provider-token', str(logged.call_args_list))

    async def test_allowed_browser_can_read_error_without_allowing_foreign_origins(self):
        with patch.object(self.main, 'ALLOWED_ORIGINS', ['http://localhost:5173']):
            allowed = await self.client.get('/__test_error', headers={'Origin': 'http://localhost:5173'})
            foreign = await self.client.get('/__test_error', headers={'Origin': 'https://untrusted.example'})
        self.assertEqual(allowed.headers['access-control-allow-origin'], 'http://localhost:5173')
        self.assertIn('Origin', allowed.headers['vary'])
        self.assertNotIn('access-control-allow-origin', foreign.headers)

    async def test_expected_http_errors_keep_their_statuses(self):
        response = await self.client.get('/__test_conflict')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {'detail': 'Already processing'})
        self.assertEqual((await self.client.get('/__test_validation')).status_code, 422)
        self.assertEqual((await self.client.get('/jobs')).status_code, 401)
        self.assertEqual((await self.client.get('/no-such-route')).status_code, 404)
        self.assertEqual((await self.client.get('/health')).status_code, 200)
