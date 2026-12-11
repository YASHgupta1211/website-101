"""Exercise payment authorization and delivery without a gateway or cloud credentials."""
import hashlib
import hmac
import json
import os
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import httpx

from app.auth import AuthUser, require_user
from app.routers import payments


class PaymentRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app.main import app
        self.app = app
        self.uid = 'test-buyer'
        self.app.dependency_overrides[require_user] = lambda: AuthUser(
            uid=self.uid, email='buyer@example.invalid', email_verified=True, phone='+919999999991')
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test')
        self.env = patch.dict(os.environ, {
            'APP_ENV': 'development', 'DATA_BACKEND': 'supabase', 'CHECKOUT_ENABLED': '1',
            'RAZORPAY_KEY_ID': 'rzp_test_fixture', 'RAZORPAY_KEY_SECRET': 'fixture',
            'RAZORPAY_WEBHOOK_SECRET': 'fixture-signing-secret', 'PILOT_ALLOWED_UIDS': '',
        })
        self.env.start()

    async def asyncTearDown(self):
        await self.client.aclose()
        self.app.dependency_overrides.pop(require_user, None)
        self.env.stop()

    async def test_disabled_checkout_does_not_send_request_and_production_fails_closed(self):
        with patch.dict(os.environ, {'APP_ENV': 'production', 'RAZORPAY_KEY_ID': 'rzp_live_fixture',
                'CHECKOUT_LIVE_APPROVED': '1', 'GENERATION_MODE': 'real', 'GENERATION_SUBMISSIONS_ENABLED': '1',
                'DAILY_USER_LIMIT': '20', 'DAILY_GLOBAL_LIMIT': '0'}), patch.object(payments, 'gateway') as remote:
            response = await self.client.post('/payments/orders', json={'pack_id': 'starter', 'request_id': str(uuid4())})
            self.assertEqual(response.status_code, 503)
            self.assertFalse((await self.client.get('/plans')).json()['checkout_enabled'])
            remote.assert_not_called()

    async def test_amount_is_selected_on_server_and_idempotent_request_does_not_create_again(self):
        api = Mock()
        received_order = {}
        def run_rpc(_api, name, **params):
            if name == 'catalog_start_purchase':
                self.assertEqual((params['p_owner'], params['p_amount'], params['p_credits']), (self.uid, 99900, 120))
                if received_order:
                    return {'create': False, 'order': received_order}
                received_order.update(id=params['p_id'], pack_id=params['p_pack'], amount=params['p_amount'],
                                      credits=params['p_credits'], created_at=0, state='creating')
                return {'create': True, 'order': received_order}
            self.assertEqual(name, 'catalog_link_purchase')
            received_order.update(state='pending', gateway_order=params['p_gateway'])
            return received_order

        def fake_gateway(method, path, *, payload):
            self.assertEqual((method, path, payload['amount'], payload['currency']), ('POST', 'orders', 99900, 'INR'))
            return {**payload, 'id': 'order_fixture'}

        request = {'pack_id': 'seller', 'request_id': str(uuid4())}
        with patch.object(payments, 'SupabaseAPI', return_value=api), patch.object(payments, 'rpc', side_effect=run_rpc), \
                patch.object(payments, 'gateway', side_effect=fake_gateway) as remote:
            rejected = await self.client.post('/payments/orders', json={**request, 'amount': 1})
            self.assertEqual(rejected.status_code, 422)
            order = await self.client.post('/payments/orders', json=request)
            retry = await self.client.post('/payments/orders', json=request)
            self.assertEqual(order.status_code, 201, order.text)
            self.assertEqual(order.json(), retry.json())
            self.assertEqual(order.json()['amount'], 99900)
            remote.assert_called_once()

    async def test_webhook_verifies_signature_and_checks_the_captured_payment(self):
        payload = {'event': 'payment.captured', 'payload': {'payment': {'entity': {
            'id': 'pay_fixture', 'order_id': 'order_fixture',
        }}}}
        raw = json.dumps(payload).encode()
        signature = hmac.new(b'fixture-signing-secret', raw, hashlib.sha256).hexdigest()
        api = Mock()
        api.rows.return_value = [{'gateway_order': 'order_fixture', 'amount': 9900, 'state': 'pending'}]
        captured = {'id': 'pay_fixture', 'order_id': 'order_fixture', 'captured': True,
                    'status': 'captured', 'amount': 9900, 'currency': 'INR'}
        with patch.object(payments, 'SupabaseAPI', return_value=api), patch.object(payments, 'rpc', return_value=True) as rpc, \
                patch.object(payments, 'gateway', return_value={**captured, 'amount': 1}) as remote:
            rejected = await self.client.post('/webhooks/razorpay', content=raw,
                                              headers={'X-Razorpay-Signature': '0' * 64})
            self.assertEqual(rejected.status_code, 401)
            remote.assert_not_called()
            await self.client.post('/webhooks/razorpay', content=raw, headers={'X-Razorpay-Signature': signature})
            rpc.assert_not_called()
            remote.return_value = captured
            saved = await self.client.post('/webhooks/razorpay', content=raw, headers={'X-Razorpay-Signature': signature})
            self.assertEqual(saved.status_code, 204)
            rpc.assert_called_once_with(api, 'catalog_capture_purchase', p_gateway='order_fixture',
                                        p_payment='pay_fixture', p_amount=9900)

    async def test_streamed_order_body_is_bounded_without_a_content_length(self):
        async def chunks():
            yield b'{"pack_id":"'
            for _ in range(5):
                yield b'x' * 65536

        with patch.object(payments, 'gateway') as remote:
            response = await self.client.post('/payments/orders', content=chunks(),
                                              headers={'Content-Type': 'application/json'})
            self.assertEqual(response.status_code, 413, response.text)
            remote.assert_not_called()
