"""WhatsApp image requests end to end, with a fake Meta connection: no messages are sent,
no Firebase accounts are created and no paid image calls are made."""
import asyncio
import gc
import hashlib
import hmac
import itertools
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import httpx
from PIL import Image

NUMBER = '919876543210'
SECRET = 'test-app-secret'


class FakeWhatsApp:
    def __init__(self, test):
        self.test = test

    def send_text(self, to, body):
        self.test.sent.append({'kind': 'text', 'to': to, 'body': body})

    def send_buttons(self, to, body, buttons):
        self.test.sent.append({'kind': 'buttons', 'to': to, 'body': body, 'options': buttons})

    def send_list(self, to, body, button, rows):
        self.test.sent.append({'kind': 'list', 'to': to, 'body': body, 'options': rows})

    def send_document(self, to, data, filename, caption, mime='image/png'):
        self.test.sent.append({'kind': 'document', 'to': to, 'body': caption, 'filename': filename, 'data': data})

    def download_media(self, media_id, max_bytes=0):
        return self.test.photo


class WhatsAppFlowTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.import_directory = tempfile.TemporaryDirectory()
        original_directory = Path.cwd()
        try:
            os.chdir(cls.import_directory.name)
            from app import main, worker, whatsapp_bot
            from app.routers import whatsapp
            from app.auth import AuthUser, require_user
            cls.main, cls.worker, cls.bot, cls.router = main, worker, whatsapp_bot, whatsapp
            cls.AuthUser = AuthUser
            cls.require_user = staticmethod(require_user)
        finally:
            os.chdir(original_directory)

    @classmethod
    def tearDownClass(cls):
        gc.collect()
        cls.import_directory.cleanup()

    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.sent = []
        self.ids = itertools.count()
        self.patches = [
            patch.dict(os.environ, {
                'DATA_BACKEND': 'sqlite', 'GENERATION_MODE': 'mock', 'DAILY_USER_LIMIT': '0', 'DAILY_GLOBAL_LIMIT': '0',
                'SUBMISSION_INTERVAL_SECONDS': '0', 'ACTIVE_USER_LIMIT': '100', 'PILOT_ALLOWED_UIDS': '',
                'WHATSAPP_ACCESS_TOKEN': 'test-token', 'WHATSAPP_PHONE_NUMBER_ID': '1000',
                'WHATSAPP_APP_SECRET': SECRET, 'WHATSAPP_VERIFY_TOKEN': 'verify',
                'PUBLIC_WEB_ORIGIN': 'https://studio.example'}),
            patch.object(self.main, 'DB_PATH', root / 'jobs.db'),
            patch.object(self.worker, 'DB_PATH', root / 'jobs.db'),
            patch.object(self.main, 'UPLOAD_DIR', root / 'uploads'),
            patch.object(self.bot, 'UPLOAD_DIR', root / 'uploads'),
            patch.object(self.worker, 'GENERATED_DIR', root / 'generated'),
            patch.object(self.main, 'GENERATED_DIR', root / 'generated'),
            patch.object(self.worker, 'MOCK_GENERATION', True),
            patch.object(self.worker, 'job_queue', asyncio.Queue()),
            patch.object(self.bot, 'WhatsAppClient', lambda: FakeWhatsApp(self)),
            # One account per number: the fake stands in for Firebase's phone lookup.
            patch.object(self.bot, 'resolve_account', lambda phone: 'wa-' + phone[1:]),
        ]
        for item in self.patches:
            item.start()
        self.main.UPLOAD_DIR.mkdir()
        self.main.init_db()
        image = BytesIO()
        Image.new('RGB', (16, 16), 'gold').save(image, format='PNG')
        self.photo = image.getvalue()
        result = BytesIO()
        Image.new('RGB', (24, 32), 'ivory').save(result, format='PNG')
        self.result = result.getvalue()
        self.uid = 'wa-' + NUMBER
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.main.app), base_url='http://test')

    async def asyncTearDown(self):
        await self.client.aclose()
        self.main.app.dependency_overrides.clear()
        for item in reversed(self.patches):
            item.stop()
        gc.collect()
        self.directory.cleanup()

    # Helpers ---------------------------------------------------------------------
    def message(self, kind, sender=NUMBER, **content):
        return {'from': sender, 'id': f'wamid.test-{next(self.ids)}', 'timestamp': '1', 'type': kind, **content}

    def text(self, body, **extra):
        return self.message('text', text={'body': body}, **extra)

    def tap(self, reply_id, title='Option'):
        kind = 'list_reply' if reply_id.split(':')[0] not in ('confirm', 'retry', 'model') else 'button_reply'
        return self.message('interactive', interactive={'type': kind, kind: {'id': reply_id, 'title': title}})

    def image(self, sender=NUMBER):
        return self.message('image', sender=sender, image={'id': 'media-1', 'mime_type': 'image/jpeg'})

    async def deliver(self, message, secret=SECRET):
        payload = {'object': 'whatsapp_business_account', 'entry': [{'id': 'waba', 'changes': [{'field': 'messages', 'value': {
            'messaging_product': 'whatsapp', 'metadata': {'phone_number_id': '1000'}, 'messages': [message]}}]}]}
        body = json.dumps(payload).encode()
        signature = 'sha256=' + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        response = await self.client.post('/webhooks/whatsapp', content=body, headers={
            'X-Hub-Signature-256': signature, 'Content-Type': 'application/json'})
        return response

    async def say(self, message):
        before = len(self.sent)
        response = await self.deliver(message)
        self.assertEqual(response.status_code, 200, response.text)
        return self.sent[before:]

    def balance(self, uid=None):
        from app.persistence import get_repository
        return get_repository(self.main.DB_PATH).get_wallet(uid or self.uid)['balance']

    def jobs(self):
        with closing(sqlite3.connect(self.main.DB_PATH)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute('SELECT * FROM jobs WHERE owner_id=? ORDER BY submitted_at, rowid', (self.uid,))]

    def chat(self):
        from app.whatsapp_store import get_store
        from app.wallet import contact_key
        return get_store(self.main.DB_PATH).get(contact_key('+' + NUMBER))

    async def run_latest_job(self):
        job = self.jobs()[-1]
        if not self.worker.MOCK_GENERATION:
            with closing(sqlite3.connect(self.main.DB_PATH)) as conn, conn:
                self.assertEqual(conn.execute('SELECT generation_mode FROM jobs WHERE job_id=?', (job['job_id'],)).fetchone()[0], 'real')
        await self.worker.process_job(job['job_id'])
        return job['job_id']

    async def answer_product_questions(self):
        replies = await self.say(self.image())
        self.assertEqual(replies[-1]['kind'], 'list')
        self.assertIn('Which piece', replies[-1]['body'])
        self.assertEqual(len(replies[-1]['options']), 9)
        replies = await self.say(self.tap('jewellery:3', 'Ring'))
        self.assertIn('Which shot', replies[-1]['body'])
        self.assertIn('Surprise me', [row[1] for row in replies[-1]['options']])
        replies = await self.say(self.tap('shot:3', 'Shop Display'))
        self.assertIn('Which background', replies[-1]['body'])
        replies = await self.say(self.text('5'))  # "You choose", by number.
        self.assertIn('Which photo size', replies[-1]['body'])
        replies = await self.say(self.text('catalogue'))  # By name, any case.
        self.assertEqual(replies[-1]['kind'], 'buttons')
        self.assertEqual([title for _, title in replies[-1]['options']], ['Confirm', 'Change', 'Cancel'])
        return replies[-1]

    # Tests -----------------------------------------------------------------------
    async def test_first_message_creates_account_with_two_credits_and_product_request_runs(self):
        replies = await self.say(self.text('Hi'))
        self.assertEqual(len(replies), 1)
        welcome = replies[0]['body']
        self.assertIn('2 free credits', welcome)
        self.assertIn('3 more free credits', welcome)
        self.assertIn('https://studio.example/signin', welcome)
        self.assertEqual(self.balance(), 2)

        confirm = await self.answer_product_questions()
        self.assertIn('*Background:* You choose', confirm['body'])
        self.assertIn('Test mode', confirm['body'])
        replies = await self.say(self.tap('confirm:yes', 'Confirm'))
        self.assertIn('Creating your image', replies[-1]['body'])
        [job] = self.jobs()
        self.assertEqual(self.worker.job_queue.get_nowait(), job['job_id'])  # The worker was woken.
        self.assertEqual(job['filename'], 'WhatsApp photo')
        self.assertEqual(json.loads(job['preferences_json']), {
            'jewellery_type': 'Ring', 'shot_style': 'Shop Display', 'export_preset': 'Catalogue', 'model_type': 'Product only'})

        # Messages while it runs do not start anything new.
        replies = await self.say(self.text('confirm'))
        self.assertIn('still being created', replies[-1]['body'])
        await self.run_latest_job()
        self.assertEqual(self.bot.deliver_ready(), 1)
        self.assertIn('test mode', self.sent[-1]['body'])
        self.assertEqual(self.chat()['state'], 'idle')
        self.assertEqual(self.bot.deliver_ready(), 0)
        self.assertEqual(self.balance(), 2)
        self.assertEqual(len(self.jobs()), 1)

    async def test_repeated_message_ids_are_handled_once(self):
        first = self.text('Hi')
        await self.say(first)
        self.assertEqual(await self.say(first), [])
        image = self.image()
        await self.say(image)
        self.assertEqual(await self.say(image), [])
        self.assertEqual(self.balance(), 2)

    async def test_real_worn_request_sends_full_quality_file_and_spends_one_credit(self):
        await self.say(self.text('hello'))
        await self.say(self.image())
        await self.say(self.tap('jewellery:3', 'Ring'))
        replies = await self.say(self.tap('shot:5', 'Modern Wear'))
        self.assertEqual(replies[-1]['kind'], 'buttons')
        self.assertIn('Who should wear it', replies[-1]['body'])
        replies = await self.say(self.tap('model:0', 'Female'))
        self.assertIn('How old', replies[-1]['body'])
        await self.say(self.text('1'))
        replies = await self.say(self.tap('skin:3', 'You choose'))
        self.assertIn('photo size', replies[-1]['body'])
        with patch.object(self.worker, 'MOCK_GENERATION', False):
            replies = await self.say(self.tap('size:1', 'Instagram Post'))
            self.assertIn('This uses 1 credit. You have 2.', replies[-1]['body'])
            self.assertIn('*Model:* Female', replies[-1]['body'])
            replies = await self.say(self.tap('confirm:yes', 'Confirm'))
            self.assertIn('1 credit is reserved', replies[-1]['body'])
            self.assertEqual(self.balance(), 1)

            def fake_generate(input_path, output_path, preferences):
                self.assertEqual(preferences['model_type'], 'Female')
                Path(output_path).write_bytes(self.result)
            with (patch.object(self.worker, 'generate_catalog_image', fake_generate),
                  patch.object(self.worker, 'source_check', return_value={'decision': 'clear', 'features': []})):
                job_id = await self.run_latest_job()
        self.assertEqual(self.jobs()[-1]['status'], 'completed')
        preferences = json.loads(self.jobs()[-1]['preferences_json'])
        self.assertEqual((preferences['shot_style'], preferences['age_range']), ('Modern Wear', '20-30'))
        self.assertNotIn('background', preferences)

        self.assertEqual(self.bot.deliver_ready(), 1)
        sent = self.sent[-1]
        self.assertEqual(sent['kind'], 'document')
        self.assertEqual(sent['data'], self.result)  # The exact file, never recompressed.
        self.assertTrue(sent['filename'].endswith(job_id[-8:] + '.png'))
        self.assertIn('https://studio.example/studio/requests', sent['body'])
        self.assertEqual(self.bot.deliver_ready(), 0)
        self.assertEqual(self.balance(), 1)

    async def test_failed_image_refunds_and_try_again_needs_a_new_confirm(self):
        await self.say(self.text('Hi'))
        await self.answer_product_questions()
        with patch.object(self.worker, 'MOCK_GENERATION', False):
            await self.say(self.tap('confirm:yes', 'Confirm'))
            self.assertEqual(self.balance(), 1)
            with (patch.object(self.worker, 'generate_catalog_image', side_effect=RuntimeError('provider')),
                  patch.object(self.worker, 'source_check', return_value={'decision': 'clear', 'features': []})):
                await self.run_latest_job()
            self.assertEqual(self.balance(), 2)
            self.assertEqual(self.bot.deliver_ready(), 1)
            self.assertIn('credit has been returned', self.sent[-1]['body'])
            self.assertEqual([title for _, title in self.sent[-1]['options']], ['Try again', 'New photo'])

            replies = await self.say(self.tap('retry:again', 'Try again'))
            self.assertEqual(replies[-1]['kind'], 'buttons')
            self.assertIn('Please check your request', replies[-1]['body'])
            self.assertEqual(len(self.jobs()), 1)  # Nothing is resubmitted without Confirm.
            await self.say(self.tap('confirm:yes', 'Confirm'))
        jobs = self.jobs()
        self.assertEqual(len(jobs), 2)
        self.assertNotEqual(jobs[0]['request_key'], jobs[1]['request_key'])
        self.assertEqual(jobs[0]['image_path'], jobs[1]['image_path'])
        self.assertEqual(self.balance(), 1)

    async def test_no_credits_left_starts_nothing(self):
        await self.say(self.text('Hi'))
        with closing(sqlite3.connect(self.main.DB_PATH)) as conn, conn:
            conn.execute('UPDATE wallets SET balance=0 WHERE owner_id=?', (self.uid,))
        await self.answer_product_questions()
        with patch.object(self.worker, 'MOCK_GENERATION', False):
            replies = await self.say(self.tap('confirm:yes', 'Confirm'))
        self.assertIn('no credits left', replies[-1]['body'])
        self.assertIn('https://studio.example/wallet', replies[-1]['body'])
        self.assertEqual(self.jobs(), [])
        self.assertEqual(self.chat()['state'], 'questions')

    async def test_unclear_and_old_replies_repeat_the_current_question(self):
        await self.say(self.text('Hi'))
        await self.say(self.image())
        replies = await self.say(self.text('banana'))
        self.assertIn('Please pick one of the options', replies[-1]['body'])
        self.assertIn('Which piece', replies[-1]['body'])
        replies = await self.say(self.tap('shot:2', 'White Background'))  # A button from another question.
        self.assertIn('Which piece', replies[-1]['body'])
        await self.say(self.tap('jewellery:0', 'Jewellery Set'))
        await self.say(self.tap('shot:8', 'Surprise me'))
        replies = await self.say(self.tap('size:4', 'WhatsApp Catalog'))
        self.assertNotIn('Background', replies[-1]['body'])
        await self.say(self.tap('confirm:yes', 'Confirm'))
        self.assertEqual(json.loads(self.jobs()[-1]['preferences_json']), {
            'jewellery_type': 'Jewellery Set', 'shot_style': 'Surprise me', 'export_preset': 'WhatsApp Catalog',
            'creative_direction': 'surprise'})

    async def test_cancel_new_photo_and_change_restart_cleanly(self):
        await self.say(self.text('Hi'))
        await self.answer_product_questions()
        first_photo = self.chat()['image_path']
        replies = await self.say(self.tap('confirm:change', 'Change'))
        self.assertIn("Let's choose again", replies[-1]['body'])
        await self.say(self.image())
        self.assertFalse(Path(first_photo).exists())  # A replaced, unused photo is removed.
        replies = await self.say(self.text('cancel'))
        self.assertIn('Cancelled', replies[-1]['body'])
        self.assertEqual(self.chat()['state'], 'idle')
        replies = await self.say(self.text('credits'))
        self.assertIn('You have 2 credits', replies[-1]['body'])
        self.assertEqual(self.jobs(), [])

    async def test_signature_is_checked_and_bot_stays_off_without_meta_credentials(self):
        response = await self.deliver(self.text('Hi'), secret='wrong')
        self.assertEqual(response.status_code, 401)
        with patch.dict(os.environ, {'WHATSAPP_ACCESS_TOKEN': ''}):
            self.assertEqual((await self.deliver(self.text('Hi'))).status_code, 200)
        self.assertEqual(self.sent, [])
        self.assertIsNone(self.chat())
        # Messages for another business number are ignored.
        other = self.text('Hi')
        payload_number = {'object': 'whatsapp_business_account', 'entry': [{'changes': [{'field': 'messages', 'value': {
            'metadata': {'phone_number_id': '9999'}, 'messages': [other]}}]}]}
        self.bot.handle_webhook_payload(payload_number)
        self.assertEqual(self.sent, [])

    async def test_whatsapp_account_uses_the_website_and_completes_profile_for_three_more(self):
        await self.say(self.text('Hi'))
        user = self.AuthUser(uid=self.uid, phone='+' + NUMBER, name='')
        self.main.app.dependency_overrides[self.require_user] = lambda: user
        account = (await self.client.get('/suite/account')).json()
        self.assertTrue(account['studio_access'])
        claim = (await self.client.post('/wallet/onboarding')).json()
        self.assertEqual((claim['awarded'], claim['profile_credits_remaining']), (0, 3))
        self.assertTrue((await self.client.get('/me')).json()['onboarding_rewards_available'])
        saved = await self.client.put('/me', json={'name': 'Asha', 'business': '', 'city': 'Pune', 'studio_role': 'personal'})
        self.assertEqual(saved.status_code, 200, saved.text)
        claim = (await self.client.post('/wallet/onboarding')).json()
        self.assertEqual(claim['awarded'], 3)
        self.assertEqual((await self.client.get('/wallet')).json()['balance'], 5)

        # A phone sign-in that never used WhatsApp keeps the existing rule: no studio, no credits.
        stranger = self.AuthUser(uid='phone-only', phone='+919000000001')
        self.main.app.dependency_overrides[self.require_user] = lambda: stranger
        self.assertFalse((await self.client.get('/suite/account')).json()['studio_access'])
        self.assertEqual((await self.client.get('/wallet')).status_code, 403)


class PhoneWelcomeCreditTests(unittest.TestCase):
    """The first 2 credits: once per email, once per number, never both on one account; 5 in total."""
    def setUp(self):
        from app.persistence import SQLiteRepository
        self.environment = patch.dict(os.environ, {'DATA_BACKEND': 'sqlite'})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.repository = SQLiteRepository(Path(self.directory.name) / 'wallet.db')
        self.repository.initialize()

    def claim(self, uid, email=None, phone=None, phone_verified=True):
        return self.repository.reconcile_onboarding(uid, email and email * 64, phone_verified, phone and phone * 64)

    def test_one_claim_per_number_and_no_double_welcome(self):
        self.assertEqual(self.claim('first', phone='a')['awarded'], 2)
        self.assertEqual(self.claim('first', phone='a')['awarded'], 0)
        second = self.claim('second', phone='a')
        self.assertEqual((second['awarded'], second['milestones']['whatsapp']), (0, 'already_used'))
        # An email account cannot add a WhatsApp welcome, and a WhatsApp account cannot add an email one.
        self.assertEqual(self.claim('email-seller', email='b')['awarded'], 2)
        self.assertEqual(self.claim('email-seller', email='b', phone='c')['awarded'], 0)
        self.assertEqual(self.claim('first', email='d', phone='a')['awarded'], 0)
        self.assertEqual(self.repository.get_wallet('first')['balance'], 2)
        self.repository.save_profile('first', 'Asha', '', city='Pune', studio_role='personal')
        self.assertEqual(self.claim('first', phone='a', phone_verified=False)['awarded'], 0)
        self.assertEqual(self.claim('first', phone='a')['awarded'], 3)
        self.assertEqual(self.claim('first', email='d', phone='a')['awarded'], 0)
        wallet = self.repository.get_wallet('first')
        self.assertEqual(wallet['balance'], 5)
        self.assertEqual(sorted(entry['kind'] for entry in wallet['entries']), ['onboarding_profile', 'onboarding_whatsapp'])

    def test_legacy_accounts_are_not_topped_up(self):
        with closing(sqlite3.connect(self.repository.path)) as conn, conn:
            conn.execute('INSERT INTO wallets(owner_id,balance) VALUES (?,10)', ('legacy',))
            conn.execute("INSERT INTO wallet_entries(entry_id,owner_id,amount,kind) VALUES ('welcome:legacy','legacy',10,'welcome')")
        self.assertEqual(self.claim('legacy', phone='e')['milestones']['whatsapp'], 'legacy')
        self.assertEqual(self.repository.get_wallet('legacy')['balance'], 10)


if __name__ == '__main__':
    unittest.main()
