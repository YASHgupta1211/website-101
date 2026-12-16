"""Razorpay checkout. Only provider-verified captures can modify the wallet."""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import time
from uuid import NAMESPACE_URL, UUID, uuid5

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.auth import AuthUser, require_verified_user
from app.job_policy import check_invitation
from app.routers.suite import require_studio_access, verified_email_and_phone
from app.supabase_backend import DataStoreError, SupabaseAPI
from app.wallet import PLANS

router = APIRouter()
logger = logging.getLogger(__name__)


def gateway_config():
    key = os.getenv('RAZORPAY_KEY_ID', '')
    mode = 'live' if os.getenv('APP_ENV') == 'production' else 'test'
    secret = os.getenv('RAZORPAY_KEY_SECRET', '')
    webhook = os.getenv('RAZORPAY_WEBHOOK_SECRET', '')
    if not (key.startswith(f'rzp_{mode}_') and secret and webhook and os.getenv('DATA_BACKEND') == 'supabase'):
        return None
    return key, secret, webhook


def checkout_enabled():
    if os.getenv('CHECKOUT_ENABLED') != '1' or not gateway_config():
        return False
    if os.getenv('APP_ENV') == 'production':
        from app.job_policy import PilotLimits
        limits = PilotLimits.from_env()
        return (os.getenv('GENERATION_MODE') == 'real' and os.getenv('GENERATION_SUBMISSIONS_ENABLED') == '1'
                and limits.daily_global > 0 and limits.daily_user > 0
                and os.getenv('CHECKOUT_LIVE_APPROVED') == '1')
    return True


def gateway(method, path, *, payload=None, headers=None):
    config = gateway_config()
    if not config:
        raise HTTPException(503, 'Payment services are not configured.')
    try:
        with httpx.Client(timeout=8, follow_redirects=False, auth=config[:2]) as client:
            response = client.request(method, 'https://api.razorpay.com/v1/' + path, json=payload, headers=headers)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError()
            return result
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, 'Payment status could not be confirmed. Check again shortly.') from None


def rpc(api, name, **params):
    return api.request('POST', '/rest/v1/rpc/' + name, json=params).json()


def provider_id(value, prefix):
    return isinstance(value, str) and re.fullmatch(prefix + r'_[A-Za-z0-9]{1,64}', value) is not None


def order_rows(api, **params):
    return api.rows('credit_orders', {'select': '*', **params})


def payment_view(order):
    state = order['state']
    if state == 'creating' and order['created_at'] + 120 < time.time():
        state = 'unavailable'
    result = {key: order[key] for key in ('id', 'pack_id', 'amount', 'credits', 'created_at')}
    result.update(state=state, refund_reference=order.get('gateway_refund'),
                  refund_failed=state == 'credited' and bool(order.get('gateway_refund')),
                  payment_reference=order.get('gateway_payment'))
    if state == 'pending' and checkout_enabled():
        result.update(gateway_order=order['gateway_order'], key_id=gateway_config()[0])
    return result


def private_order(api, order_id, uid):
    rows = order_rows(api, id='eq.' + str(order_id), owner_id='eq.' + uid, limit='1')
    if not rows:
        raise HTTPException(404, 'Purchase not found.')
    return rows[0]


def require_buyer(user: AuthUser = Depends(require_verified_user)):
    if user.demo or user.local_guest or not verified_email_and_phone(user):
        raise HTTPException(403, 'Verify your email and phone before buying credits.')
    return user


class PurchaseBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    pack_id: str = Field(max_length=32)
    request_id: UUID


@router.post('/payments/orders', status_code=201)
def create_order(body: PurchaseBody, user: AuthUser = Depends(require_buyer)):
    if not checkout_enabled():
        raise HTTPException(503, 'Credit purchases are not available right now.')
    check_invitation(user.uid)
    plan = next((plan for plan in PLANS if plan['id'] == body.pack_id), None)
    if not plan:
        raise HTTPException(422, 'Choose an available credit pack.')
    api = SupabaseAPI()
    order_id = uuid5(NAMESPACE_URL, f'jewel-studio:checkout:{user.uid}:{body.request_id}')
    record = rpc(api, 'catalog_start_purchase', p_id=str(order_id), p_owner=user.uid, p_pack=plan['id'],
                 p_amount=plan['price'] * 100, p_credits=plan['credits'])
    if record.get('limited'):
        raise HTTPException(429, 'Too many checkout attempts. Try again in a few minutes.')
    order = record['order']
    if order['pack_id'] != body.pack_id:
        raise HTTPException(409, 'This checkout reference already belongs to another pack.')
    if record['create']:
        # No payment dialog can open until the provider ID is saved. A request
        # with an uncertain outcome is never resent with the same intent.
        remote = gateway('POST', 'orders', payload={
            'amount': order['amount'], 'currency': 'INR', 'receipt': order_id.hex, 'partial_payment': False,
        })
        if (remote.get('amount') != order['amount'] or remote.get('currency') != 'INR'
                or remote.get('receipt') != order_id.hex or not provider_id(remote.get('id'), 'order')):
            raise HTTPException(503, 'The payment order could not be confirmed.')
        order = rpc(api, 'catalog_link_purchase', p_id=str(order_id), p_gateway=remote['id'])
        if not order:
            raise HTTPException(503, 'The payment order could not be saved.')
    return payment_view(order)


@router.get('/payments/orders')
def list_orders(user: AuthUser = Depends(require_studio_access)):
    if not gateway_config() or user.demo or user.local_guest:
        return []
    orders = order_rows(SupabaseAPI(), owner_id='eq.' + user.uid, order='created_at.desc,id.desc', limit='25')
    return [payment_view(order) for order in orders]


def apply_capture(api, order, payment):
    if (payment.get('status') != 'captured' or payment.get('captured') is not True
            or payment.get('currency') != 'INR' or payment.get('order_id') != order['gateway_order']
            or payment.get('amount') != order['amount'] or payment.get('amount_refunded', 0) != 0
            or not provider_id(payment.get('id'), 'pay')):
        return False
    return rpc(api, 'catalog_capture_purchase', p_gateway=order['gateway_order'],
               p_payment=payment['id'], p_amount=payment['amount'])


def refund_receipt(order):
    return UUID(order['id']).hex + '-' + str(order['refund_attempt'])


def apply_refund(api, order, refund):
    if (refund.get('payment_id') != order['gateway_payment'] or refund.get('amount') != order['amount']
            or refund.get('receipt') != refund_receipt(order) or not provider_id(refund.get('id'), 'rfnd')):
        return False
    return rpc(api, 'catalog_cash_refund_status', p_id=order['id'], p_attempt=order['refund_attempt'],
               p_refund=refund['id'], p_state=refund.get('status', 'pending'))


def reconcile(api, order):
    claimed = rpc(api, 'catalog_claim_payment_check', p_id=order['id'])
    if not claimed:
        return
    if claimed['state'] == 'pending' and provider_id(claimed['gateway_order'], 'order'):
        data = gateway('GET', f"orders/{claimed['gateway_order']}/payments")
        for payment in data.get('items', []):
            if apply_capture(api, claimed, payment):
                break
    elif claimed['state'] == 'refunding' and provider_id(claimed['gateway_payment'], 'pay'):
        data = gateway('GET', f"payments/{claimed['gateway_payment']}/refunds")
        for refund in data.get('items', []):
            if apply_refund(api, claimed, refund):
                break


@router.post('/payments/orders/{order_id}/check')
def check_order(order_id: UUID, user: AuthUser = Depends(require_studio_access)):
    if not gateway_config() or user.demo or user.local_guest:
        raise HTTPException(404, 'Purchase not found.')
    api = SupabaseAPI()
    order = private_order(api, order_id, user.uid)
    if order['state'] in ('pending', 'refunding'):
        reconcile(api, order)
        order = private_order(api, order_id, user.uid)
    return payment_view(order)


class RefundBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    reason: str = Field(pattern=r'^(duplicate_charge|service_issue|required_refund)$')


@router.post('/payments/admin/orders/{order_id}/refund')
def refund_order(order_id: UUID, body: RefundBody, user: AuthUser = Depends(require_buyer)):
    staff = {uid.strip() for uid in os.getenv('PAYMENTS_ADMIN_UIDS', '').split(',') if uid.strip()}
    if not gateway_config() or user.uid not in staff:
        raise HTTPException(404, 'Page unavailable.')
    api = SupabaseAPI()
    order = rpc(api, 'catalog_begin_cash_refund', p_id=str(order_id), p_staff=user.uid, p_reason=body.reason)
    if not order:
        raise HTTPException(409, 'The order cannot be refunded while it is unpaid or its credits are in active jobs.')
    if order['state'] == 'refunded' or order.get('gateway_refund'):
        return payment_view(order)
    if not provider_id(order.get('gateway_payment'), 'pay'):
        raise HTTPException(409, 'The verified payment is unavailable.')
    receipt = refund_receipt(order)
    refund = gateway('POST', f"payments/{order['gateway_payment']}/refund",
                     payload={'amount': order['amount'], 'receipt': receipt, 'speed': 'normal'},
                     headers={'X-Refund-Idempotency': receipt})
    if not apply_refund(api, order, refund):
        raise HTTPException(503, 'The refund is being checked. Do not issue a second refund.')
    return payment_view(private_order(api, order_id, order['owner_id']))


def webhook_event(event):
    kind = event.get('event', '')
    payload = event.get('payload', {})
    api = SupabaseAPI()
    if kind in ('payment.captured', 'order.paid'):
        payment = payload.get('payment', {}).get('entity', {})
        if provider_id(payment.get('id'), 'pay') and provider_id(payment.get('order_id'), 'order'):
            rows = order_rows(api, gateway_order='eq.' + payment['order_id'], limit='1')
            if rows and rows[0]['state'] == 'pending':
                verified = gateway('GET', 'payments/' + payment['id'])
                if not apply_capture(api, rows[0], verified):
                    logger.warning('A gateway capture did not match the recorded order.')
    elif kind in ('refund.created', 'refund.processed', 'refund.failed'):
        refund = payload.get('refund', {}).get('entity', {})
        if provider_id(refund.get('id'), 'rfnd') and provider_id(refund.get('payment_id'), 'pay'):
            rows = order_rows(api, gateway_payment='eq.' + refund['payment_id'], state='eq.refunding', limit='1')
            if rows:
                verified = gateway('GET', f"payments/{refund['payment_id']}/refunds/{refund['id']}")
                apply_refund(api, rows[0], verified)
    elif kind.startswith('payment.dispute.'):
        logger.warning('Payment dispute reported. Review the gateway dashboard.')


@router.post('/webhooks/razorpay', status_code=204)
async def razorpay_webhook(request: Request):
    config = gateway_config()
    if not config:
        raise HTTPException(404, 'Page unavailable.')
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 256 * 1024:
            raise HTTPException(413, 'Webhook payload is too large.')
        raw.extend(chunk)
    signature = request.headers.get('x-razorpay-signature', '')
    expected = hmac.new(config[2].encode(), raw, hashlib.sha256).hexdigest()
    if not re.fullmatch(r'[0-9a-f]{64}', signature) or not hmac.compare_digest(signature, expected):
        raise HTTPException(401, 'Invalid payment notification.')
    try:
        event = json.loads(raw)
        if not isinstance(event, dict):
            raise ValueError()
    except ValueError:
        raise HTTPException(400, 'Invalid payment notification.') from None
    await run_in_threadpool(webhook_event, event)


def check_due_orders():
    api = SupabaseAPI()
    now = int(time.time())
    orders = order_rows(api, next_check_at=f'lte.{now}',
                        order='next_check_at.asc,id.asc', limit='10',
                        **{'or': f'(state.eq.refunding,and(state.eq.pending,created_at.gte.{now-7*86400}))'})
    for order in orders:
        try:
            reconcile(api, order)
        except (DataStoreError, HTTPException):
            logger.warning('A pending payment could not be reconciled.')


async def payment_reconciliation_loop():
    while True:
        try:
            await asyncio.to_thread(check_due_orders)
        except (DataStoreError, HTTPException):
            logger.warning('Payment reconciliation could not run.')
        await asyncio.sleep(60)
