"""WhatsApp image requests: a seller sends a photo, answers the studio's questions, confirms,
and gets the finished image back in the chat as a full-quality file.

Same account, wallet, history and job pipeline as the website. Each request is one image and
one credit, reserved atomically when the seller taps Confirm. Failures refund through the
existing wallet triggers; the bot never resubmits a request without a fresh Confirm.
"""
import hashlib
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from app import worker
from app.job_dispatch import enqueue_saved_job, job_executor
from app.job_policy import MESSAGES, PilotLimits, SubmissionError, check_generation_enabled, email_only_pilot, invited_uids
from app.job_status import progress
from app.persistence import get_repository
from app.services import whatsapp_conversation as flow
from app.services.uploads import UPLOAD_TYPES, normalize_image_bytes
from app.services.whatsapp_api import PhotoTooLarge, WhatsAppClient, WhatsAppError
from app.shared_demo import demo_enabled
from app.supabase_backend import get_files
from app.wallet import contact_key
from app.whatsapp_accounts import AccountUnavailable, resolve_account
from app.whatsapp_store import get_store, whatsapp_enabled

UPLOAD_DIR = Path('uploads')
logger = logging.getLogger(__name__)
PENDING = ('received', 'queued', 'processing')
HELLO = {'hi', 'hii', 'hello', 'hey', 'namaste', 'start'}
HELP = {'help', 'menu', '?'}
NEW = {'new', 'new photo', 'restart'}
CANCEL = {'cancel', 'stop'}
CREDITS = {'credits', 'credit', 'balance', 'wallet'}
CONFIRM_WORDS = {'confirm', 'yes', 'ok', 'okay'}
SEND_PHOTO = 'Send a photo of your jewellery to begin.'
COMMANDS = ('Reply *new* to start over with a new photo, *cancel* to stop this request, '
            'or *credits* to see your balance.')
STALE_DELIVERY_SECONDS = 300
MAX_DELIVERY_ATTEMPTS = 5

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def chat_lock(wa_id):
    # Messages from one number are handled one at a time in this process. Credit
    # reservations stay idempotent across processes through the request key.
    with _locks_guard:
        return _locks.setdefault(wa_id, threading.Lock())


def site_link(path):
    origin = os.getenv('PUBLIC_WEB_ORIGIN', '').strip().rstrip('/')
    return origin + path if origin.startswith('https://') else ''


def generation_mode():
    return 'mock' if worker.MOCK_GENERATION else 'real'


def notify_worker(job_id):
    """Wake the worker after the request is saved. The database row is what counts; this only saves a poll."""
    if job_executor() != 'inline':
        enqueue_saved_job(job_id, worker.job_queue)
        return
    try:
        # Background tasks run in a worker thread; the queue belongs to the event loop.
        from anyio.from_thread import run_sync
        run_sync(enqueue_saved_job, job_id, worker.job_queue)
    except RuntimeError:
        enqueue_saved_job(job_id, worker.job_queue)


def handle_webhook_payload(payload):
    """Runs after the signed webhook is acknowledged. Never raises."""
    if not whatsapp_enabled() or not isinstance(payload, dict):
        return
    own_number = os.getenv('WHATSAPP_PHONE_NUMBER_ID', '').strip()
    for entry in payload.get('entry') or []:
        for change in (entry.get('changes') or []) if isinstance(entry, dict) else []:
            if not isinstance(change, dict) or change.get('field') != 'messages':
                continue
            value = change.get('value') or {}
            if not isinstance(value, dict) or (value.get('metadata') or {}).get('phone_number_id') != own_number:
                continue
            for message in value.get('messages') or []:
                if isinstance(message, dict):
                    handle_message(message)


def handle_message(message):
    wa_id = str(message.get('from') or '')
    message_id = str(message.get('id') or '')
    if not re.fullmatch(r'[1-9]\d{7,14}', wa_id) or not 0 < len(message_id) <= 256:
        return
    try:
        store = get_store(worker.DB_PATH)
        if not store.claim_message(message_id):
            return
        client = WhatsAppClient()
    except Exception as error:
        logger.error('WhatsApp message could not be accepted (%s).', type(error).__name__)
        return
    with chat_lock(wa_id):
        try:
            Chat(store, client, wa_id).handle(message)
        except Exception as error:
            # Never log message text, numbers or provider bodies.
            logger.error('WhatsApp message failed (%s).', type(error).__name__)
            try:
                client.send_text(wa_id, 'Sorry, something went wrong on our side. Please send that again in a minute.')
            except Exception:
                pass


def read_reply(message):
    kind = message.get('type')
    if kind == 'text':
        return '', str((message.get('text') or {}).get('body') or '')[:500]
    if kind == 'interactive':
        interactive = message.get('interactive') or {}
        reply = interactive.get('list_reply') or interactive.get('button_reply') or {}
        return str(reply.get('id') or '')[:64], str(reply.get('title') or '')[:64]
    if kind == 'button':
        return '', str((message.get('button') or {}).get('text') or '')[:64]
    return '', ''


class Chat:
    def __init__(self, store, client, wa_id):
        self.store = store
        self.client = client
        self.wa_id = wa_id
        self.phone = '+' + wa_id
        self.key = contact_key(self.phone)
        self.repository = get_repository(worker.DB_PATH)
        self.row = None
        self.uid = ''

    # Messages -----------------------------------------------------------------
    def say(self, text):
        self.client.send_text(self.wa_id, text)

    def ask(self, step, intro=''):
        if step == 'confirm':
            self.ask_confirm(intro)
            return
        kind, *parts = flow.question(step, intro)
        if kind == 'buttons':
            self.client.send_buttons(self.wa_id, *parts)
        else:
            self.client.send_list(self.wa_id, *parts)

    def balance(self):
        return self.repository.get_wallet(self.uid)['balance']

    def ask_confirm(self, intro=''):
        answers = self.answers()
        cost = ('Test mode: this request is free.' if generation_mode() == 'mock'
                else f'This uses 1 credit. You have {self.balance()}.')
        body = (intro + '\n\n' if intro else '') + 'Please check your request:\n\n' + flow.summary(answers) + '\n\n' + cost
        self.client.send_buttons(self.wa_id, body, [('confirm:yes', 'Confirm'), ('confirm:change', 'Change'),
                                                    ('confirm:cancel', 'Cancel')])

    # State --------------------------------------------------------------------
    def answers(self):
        return json.loads(self.row['answers_json'] or '{}')

    def save(self, **values):
        self.store.update(self.key, values)
        self.row = {**self.row, **values}

    def reset(self):
        previous = self.row.get('image_path')
        self.save(state='idle', answers_json='{}', image_path=None, request_id=None, delivery_attempts=0)
        self.discard(previous)

    def discard(self, location):
        """Delete a chat photo that no request uses, such as one replaced before confirming."""
        if not location:
            return
        try:
            if not self.repository.source_in_use(location):
                get_files(UPLOAD_DIR, worker.GENERATED_DIR).delete(location)
        except Exception as error:
            logger.warning('An unused WhatsApp photo was not removed (%s).', type(error).__name__)

    # Handling -----------------------------------------------------------------
    def handle(self, message):
        if email_only_pilot() or demo_enabled():
            self.say('Jewel Studio is not available on WhatsApp yet.')
            return
        try:
            self.uid = resolve_account(self.phone)
        except AccountUnavailable:
            self.say('This number cannot use Jewel Studio right now. Please contact us for help.')
            return
        except HTTPException:
            self.say('Jewel Studio is temporarily unavailable. Please try again later.')
            return
        invited = invited_uids()
        if invited and self.uid not in invited:
            self.say(MESSAGES['INVITE_REQUIRED'])
            return
        self.row = self.store.get(self.key)
        welcomed = False
        if self.row is None or self.row['owner_id'] != self.uid:
            self.start_chat()
            welcomed = True
        kind = message.get('type')
        if kind in ('image', 'document'):
            self.photo(message, kind)
            return
        reply_id, text = read_reply(message)
        command = text.strip().casefold()
        state = self.row['state']
        if command in CREDITS:
            self.say(f'You have {self.balance()} credits. Each image uses 1 credit.')
            return
        if command in HELP:
            self.say('Send a jewellery photo, answer a few quick questions, and confirm. '
                     'Your image arrives here as a full-quality file. ' + COMMANDS)
            return
        if state in ('generating', 'delivering'):
            self.say("Your image is still being created. I'll send it here as soon as it's ready.")
            return
        if command in NEW or reply_id == 'retry:new':
            self.reset()
            self.say(SEND_PHOTO)
            return
        if command in CANCEL or reply_id == 'confirm:cancel':
            self.reset()
            self.say('Cancelled. Send a photo whenever you are ready.')
            return
        if state == 'retry':
            if reply_id == 'retry:again' or command in ('try again', 'again', 'retry'):
                self.save(state='questions', request_id=uuid4().hex)
                self.ask_confirm()
            else:
                self.offer_retry('Would you like to try this request again?')
            return
        if state != 'questions':
            if not welcomed:
                self.say(SEND_PHOTO if command in HELLO else 'To create an image, ' + SEND_PHOTO[0].lower() + SEND_PHOTO[1:])
            return
        answers = self.answers()
        step = flow.next_step(answers)
        if step == 'confirm':
            if reply_id == 'confirm:yes' or (not reply_id and command in CONFIRM_WORDS):
                self.submit()
            elif reply_id == 'confirm:change' or command == 'change':
                self.save(answers_json='{}', request_id=uuid4().hex)
                self.ask('jewellery', "Let's choose again.")
            else:
                self.ask_confirm()
            return
        value = flow.parse_reply(step, reply_id, text)
        if value is None:
            self.ask(step, 'Please pick one of the options.')
            return
        answers = flow.answer(answers, step, value)
        self.save(answers_json=json.dumps(answers))
        self.ask(flow.next_step(answers))

    def start_chat(self):
        """First message from this number (or the number moved to another account)."""
        fresh = {'owner_id': self.uid, 'phone': self.phone, 'state': 'idle', 'answers_json': '{}',
                 'image_path': None, 'request_id': None, 'job_id': None, 'delivery_attempts': 0}
        if self.row is None:
            self.store.create({'wa_key': self.key, **fresh})
        else:
            self.store.update(self.key, fresh)
        self.row = self.store.get(self.key)
        result = self.repository.reconcile_onboarding(self.uid, None, True, self.key)
        lines = ['Welcome to Jewel Studio! Send a photo of your jewellery and I will turn it into a catalogue image.']
        if result.get('awarded'):
            lines.append(f"You have {result['awarded']} free credits to start. Each image uses 1 credit.")
        remaining = result.get('profile_credits_remaining') or 0
        if remaining:
            where = site_link('/signin')
            lines.append(f'Get {remaining} more free credits: sign in on the Jewel Studio website'
                         + (f' ({where})' if where else '') + ' with this phone number and complete your profile.')
        lines.append(SEND_PHOTO)
        self.say('\n\n'.join(lines))

    def photo(self, message, kind):
        if self.row['state'] in ('generating', 'delivering'):
            self.say("Your image is still being created. Send your next photo once it arrives.")
            return
        media = message.get(kind) or {}
        if kind == 'document' and media.get('mime_type') not in UPLOAD_TYPES:
            self.say('Please send a JPG or PNG photo.')
            return
        if not isinstance(media.get('id'), str) or not media['id']:
            self.say('I could not open that photo. Please send it again.')
            return
        try:
            png = normalize_image_bytes(self.client.download_media(media['id']))
        except PhotoTooLarge:
            self.say('That photo is too large. Please send one under 10 MB.')
            return
        except HTTPException as error:
            self.say('That photo is too large in pixels. Please send a smaller one.' if error.status_code == 413
                     else 'I could not open that photo. Please send a JPG or PNG photo.')
            return
        request_id = uuid4().hex
        location = get_files(UPLOAD_DIR, worker.GENERATED_DIR).save_source(self.uid, 'wa-' + request_id, png)
        previous = self.row.get('image_path')
        self.save(state='questions', answers_json='{}', image_path=location, request_id=request_id,
                  job_id=None, delivery_attempts=0)
        self.discard(previous)
        self.ask('jewellery', 'Got your photo.')

    def submit(self):
        answers = self.answers()
        try:
            preferences = flow.preferences(answers)
        except ValueError:
            self.save(answers_json='{}', request_id=uuid4().hex)
            self.ask('jewellery', "Some choices didn't fit together. Let's choose again.")
            return
        try:
            check_generation_enabled()
        except HTTPException:
            self.say('New image requests are paused right now. Please tap Confirm again later.')
            return
        brief = json.dumps(preferences, sort_keys=True)
        job = {
            'job_id': str(uuid4()), 'status': 'received', 'image_path': self.row['image_path'],
            'preferences_json': brief, 'owner_id': self.uid, 'filename': 'WhatsApp photo',
            'created_at': datetime.now(timezone.utc).isoformat(),
            # One key per confirmed request: a repeated Confirm can never charge twice.
            'request_key': 'whatsapp-' + self.row['request_id'],
            'request_hash': hashlib.sha256((self.row['image_path'] + brief).encode()).hexdigest(),
            'source_ready': True, 'generation_mode': generation_mode(),
        }
        try:
            saved, _ = self.repository.reserve_job(job, PilotLimits.from_env())
        except SubmissionError as error:
            self.say(self.submission_message(error.code))
            return
        # A repeated key returns the request already made; delivery reports whatever state it reached.
        self.save(state='generating', job_id=saved['job_id'], delivery_attempts=0)
        notify_worker(saved['job_id'])
        cost = 'Test mode: no credit is used.' if job['generation_mode'] == 'mock' else '1 credit is reserved; it is returned if the image fails.'
        self.say(f"Creating your image now. This usually takes a minute or two, and I'll send it here.\n\n{cost}")

    def submission_message(self, code):
        if code == 'INSUFFICIENT_CREDITS':
            wallet = site_link('/wallet')
            return ('You have no credits left, so this image was not started.'
                    + (f' See your wallet and plans at {wallet}' if wallet else ''))
        if code == 'RATE_LIMIT':
            return 'Please wait a few seconds, then tap Confirm again.'
        if code == 'ACTIVE_LIMIT':
            return 'You already have an image being created. Tap Confirm again once it is ready.'
        if code == 'IDEMPOTENCY_MISMATCH':
            self.save(request_id=uuid4().hex)
            return 'Please tap Confirm again.'
        return MESSAGES.get(code, 'This image could not be started. Please try again later.')

    def offer_retry(self, text):
        self.client.send_buttons(self.wa_id, text, [('retry:again', 'Try again'), ('retry:new', 'New photo')])


# Delivery ----------------------------------------------------------------------
async def whatsapp_delivery_loop(interval=5):
    """Inline mode: check every few seconds for finished requests to send back."""
    import asyncio
    last_prune = 0.0
    while True:
        try:
            while await asyncio.to_thread(deliver_ready):
                pass
            if time.time() - last_prune > 86400:
                await asyncio.to_thread(prune_messages)
                last_prune = time.time()
        except Exception as error:
            logger.error('WhatsApp delivery unavailable (%s).', type(error).__name__)
        await asyncio.sleep(interval)


def prune_messages(days=7):
    # Meta resends for about a day; a week of handled ids is plenty to recognise repeats.
    get_store(worker.DB_PATH).prune_messages(int(time.time()) - days * 86400)


def deliver_ready(limit=20):
    """Send finished, failed or test-mode results for chats waiting on a request."""
    if not whatsapp_enabled():
        return 0
    store = get_store(worker.DB_PATH)
    repository = get_repository(worker.DB_PATH)
    client = WhatsAppClient()
    delivered = 0
    for row in store.waiting(limit, stale_before=int(time.time()) - STALE_DELIVERY_SECONDS):
        job = repository.get_job(row['job_id'], row['owner_id']) if row.get('job_id') else None
        if job is not None and job['status'] in PENDING:
            continue
        wa_id = row['phone'].removeprefix('+')
        with chat_lock(wa_id):
            # Claim the delivery so another process or a repeated sweep cannot send it twice.
            if not store.update(row['wa_key'], {'state': 'delivering'},
                                expect={'state': row['state'], 'job_id': row['job_id'], 'updated_at': row['updated_at']}):
                continue
            try:
                outcome = send_result(client, wa_id, row, job)
            except Exception as error:
                attempts = int(row.get('delivery_attempts') or 0) + 1
                logger.error('WhatsApp delivery deferred (%s).', type(error).__name__)
                values = {'state': 'generating', 'delivery_attempts': attempts}
                if attempts >= MAX_DELIVERY_ATTEMPTS:
                    # The image stays in the seller's website history.
                    values = {'state': 'idle', 'answers_json': '{}', 'image_path': None, 'delivery_attempts': attempts}
                store.update(row['wa_key'], values, expect={'state': 'delivering'})
                continue
            store.update(row['wa_key'], outcome, expect={'state': 'delivering'})
            delivered += 1
    return delivered


def send_result(client, wa_id, row, job):
    """Sends the message for a finished request and returns the chat's next state."""
    idle = {'state': 'idle', 'answers_json': '{}', 'image_path': None, 'delivery_attempts': 0}
    if job is None:
        client.send_text(wa_id, 'That request was removed. Send a new photo whenever you are ready.')
        return idle
    answers = json.loads(row['answers_json'] or '{}')
    if job['status'] == 'completed':
        files = get_files(UPLOAD_DIR, worker.GENERATED_DIR)
        data = files.read(files.location(job['owner_id'], job['job_id'], 'result.png'))
        name = re.sub(r'[^a-z0-9]+', '-', flow.title(answers).lower()).strip('-') or 'image'
        history = site_link('/studio/requests')
        caption = (f'{flow.title(answers)} is ready. This is the full-quality file: tap it to open or save.'
                   + (f'\n\nSee all your creations: {history}' if history else '')
                   + '\n\nSend another photo to create more.')
        client.send_document(wa_id, data, f"jewel-studio-{name}-{job['job_id'][-8:]}.png", caption)
        return idle
    if job['status'] == 'mock_completed':
        client.send_text(wa_id, 'Your request worked, but the studio is in test mode, so no image was created. '
                                'No credits were used. Send another photo to try again.')
        return idle
    message = progress(job)['message']
    if (job.get('error_code') or '').startswith('PHOTO_'):
        client.send_text(wa_id, message + '\n\nPlease send a new photo.')
        return idle
    client.send_buttons(wa_id, message + '\n\nWould you like to try again?',
                        [('retry:again', 'Try again'), ('retry:new', 'New photo')])
    return {'state': 'retry', 'delivery_attempts': 0}
