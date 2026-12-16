"""Isolated API/worker checks; no real provider calls or development data writes."""
import asyncio
import gc
import json
import os
import tempfile
import time
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import httpx
from PIL import Image


class CatalogFlowTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        # The current router initializes mock storage at import time.
        cls.import_directory = tempfile.TemporaryDirectory()
        original_directory = Path.cwd()
        try:
            os.chdir(cls.import_directory.name)
            from app import main, worker
            from app.routers import whatsapp
            cls.main = main
            cls.worker = worker
            cls.whatsapp = whatsapp
            from app.auth import AuthUser, require_user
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
        self.patches = [
            patch.dict(os.environ, {"DATA_BACKEND": "sqlite", "GENERATION_MODE": "mock", "DAILY_USER_LIMIT": "1000", "DAILY_GLOBAL_LIMIT": "10000", "SUBMISSION_INTERVAL_SECONDS": "0", "ACTIVE_USER_LIMIT": "100", "PILOT_ALLOWED_UIDS": ""}),
            patch.object(self.main, 'DB_PATH', root / 'jobs.db'),
            patch.object(self.worker, 'DB_PATH', root / 'jobs.db'),
            patch.object(self.whatsapp, 'DB_PATH', root / 'jobs.db'),
            patch.object(self.main, 'UPLOAD_DIR', root / 'uploads'),
            patch.object(self.whatsapp, 'MOCK_UPLOAD_DIR', root / 'uploads'),
            patch.object(self.worker, 'GENERATED_DIR', root / 'generated'),
            patch.object(self.main, 'GENERATED_DIR', root / 'generated'),
            patch.object(self.worker, 'MOCK_GENERATION', True),
        ]
        queue = asyncio.Queue()
        for module in (self.main, self.worker, self.whatsapp):
            self.patches.append(patch.object(module, 'job_queue', queue))
        for item in self.patches:
            item.start()
        self.main.UPLOAD_DIR.mkdir()
        self.user = self.AuthUser(uid='seller-a', email='a@example.com', name='Seller A', email_verified=True)
        self.main.app.dependency_overrides[self.require_user] = lambda: self.user
        self.main.init_db()
        from app.suite_store import SuiteStore
        import sqlite3
        from contextlib import closing
        for uid in ('seller-a', 'seller-b', 'phone-user'):
            SuiteStore(self.main.DB_PATH).put('legacy_owners', {'id':uid,'shop_id':'','owner_id':uid,'data':{},'created_at':1})
            with closing(sqlite3.connect(self.main.DB_PATH)) as conn, conn:
                conn.execute('INSERT OR IGNORE INTO wallets(owner_id,balance) VALUES (?,10)',(uid,))
                conn.execute("INSERT OR IGNORE INTO wallet_entries(entry_id,owner_id,amount,kind) VALUES (?,?,10,'welcome')",('welcome:'+uid,uid))
        self.whatsapp.init_mock_sessions()
        image = BytesIO()
        Image.new('RGB', (16, 16), 'white').save(image, format='PNG')
        self.image = image.getvalue()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.main.app),
            base_url='http://test',
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        self.main.app.dependency_overrides.clear()
        for item in reversed(self.patches):
            item.stop()
        gc.collect()
        self.directory.cleanup()

    async def submit(self, data=None):
        return await self.client.post(
            '/jobs', data=data or {},
            files={'image': ('photo.png', self.image, 'image/png')},
        )

    async def run_job(self, job_id):
        if not self.worker.MOCK_GENERATION:
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(self.main.DB_PATH)) as conn, conn:
                conn.execute("UPDATE jobs SET generation_mode='real' WHERE job_id=?", (job_id,))
        self.assertEqual(await self.worker.job_queue.get(), job_id)
        try:
            await self.worker.process_job(job_id)
        finally:
            self.worker.job_queue.task_done()

    async def test_health_and_background_presets(self):
        self.assertEqual((await self.client.get('/health')).json(), {'status': 'ok'})
        for style, background in [('ivory', 'Soft ivory'), ('sand', 'Warm sand'), ('midnight', 'Midnight')]:
            response = await self.submit({'style': style})
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()['job_id']
            await self.run_job(job_id)
            _, preferences = self.worker.get_job_data(job_id)
            self.assertEqual(preferences, {'model_type': 'Product only', 'background': background})
            prompt = (self.worker.GENERATED_DIR / f'{job_id}.txt').read_text()
            self.assertIn(f'- Setting: {background}: ', prompt)
            self.assertNotIn('\nMODEL:\n', prompt)
            self.assertEqual((await self.client.get(f'/jobs/{job_id}')).json()['status'], 'mock_completed')
            self.assertEqual((await self.client.get(f'/jobs/{job_id}/result')).status_code, 409)

    async def test_model_preferences_reach_prompt(self):
        for model in ('Female', 'Male'):
            preferences = {'model_type': model, 'age_range': 'Mature adult', 'skin_tone': 'Deep', 'outfit': 'Formal', 'background': 'Wedding'}
            response = await self.submit({'preferences': json.dumps(preferences)})
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()['job_id']
            await self.run_job(job_id)
            self.assertEqual(self.worker.get_job_data(job_id)[1], preferences)
            prompt = (self.worker.GENERATED_DIR / f'{job_id}.txt').read_text(encoding='utf-8')
            for value in preferences.values():
                self.assertIn(value, prompt)
            self.assertIn('\nMODEL:\n', prompt)

    async def test_age_bands_and_modern_outfit_reach_saved_prompt(self):
        for age in ('20-25', '25-30', '30-35', '35-40', '40-45', '45-50', '50-55', '55-60', '60+'):
            preferences = {'model_type': 'Female', 'age_range': age, 'outfit': 'Modern', 'use_case': 'Instagram post'}
            response = await self.submit({'preferences': json.dumps(preferences)})
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()['job_id']
            await self.run_job(job_id)
            if hasattr(self, 'objects'):
                from app.supabase_backend import get_files
                files = get_files()
                prompt = files.read(files.location(self.user.uid, job_id, 'prompt.txt')).decode('utf-8')
            else:
                prompt = (self.worker.GENERATED_DIR / f'{job_id}.txt').read_text(encoding='utf-8')
            self.assertIn('apparent age ' + age, prompt)
            self.assertIn('- Outfit: Modern: ', prompt)
        response = await self.submit({'preferences': json.dumps({'model_type': 'Female', 'age_range': '15-20'})})
        self.assertEqual(response.status_code, 422)

    async def test_each_job_gets_its_own_art_direction(self):
        from app.supabase_backend import get_files
        preferences = {'model_type': 'Female', 'skin_tone': 'Deep', 'outfit': 'Traditional', 'background': 'Wedding'}
        prompts = []
        for _ in range(2):
            response = await self.submit({'preferences': json.dumps(preferences)})
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()['job_id']
            await self.run_job(job_id)
            # The seed is added in the worker only; saved choices stay unchanged.
            self.assertNotIn('variation_seed', self.worker.get_job_data(job_id)[1])
            if hasattr(self, 'objects'):
                files = get_files()
                prompts.append(files.read(files.location(self.user.uid, job_id, 'prompt.txt')).decode())
            else:
                prompts.append((self.worker.GENERATED_DIR / f'{job_id}.txt').read_text(encoding='utf-8'))
        self.assertNotEqual(prompts[0], prompts[1])
        for prompt in prompts:
            self.assertIn('skin tone Deep', prompt)
            self.assertIn('- Setting: Wedding: ', prompt)
        forged = await self.submit({'preferences': json.dumps({**preferences, 'variation_seed': 'fixed'})})
        self.assertEqual(forged.status_code, 422)

    async def test_presentation_briefs_are_distinct_and_compact(self):
        from app.services.prompt_builder import build_catalog_prompt
        briefs = {use: build_catalog_prompt({'model_type': 'Product only', 'use_case': use}) for use in ('Product catalog', 'Instagram post', 'WhatsApp sharing')}
        self.assertIn('generous edge clearance', briefs['Product catalog'])
        self.assertIn('asymmetric placement', briefs['Instagram post'])
        self.assertIn('thumbnail size', briefs['WhatsApp sharing'])
        for prompt in briefs.values():
            self.assertIn('PRODUCT (never change):', prompt)
            self.assertIn('same counts, order, spacing', prompt)
            self.assertIn('- Light and mood: ', prompt)
            self.assertNotIn('\nMODEL:\n', prompt)
            # The product-brief cap in test_prompt_variety.py (PRODUCT_CAP).
            self.assertLessEqual(len(prompt.split()), 430)

    async def test_model_framing_and_skin_override_every_destination(self):
        from app.services.prompt_builder import build_catalog_prompt
        for model in ('Female', 'Male'):
            for destination in ('Product catalog', 'Instagram post', 'WhatsApp sharing'):
                prompt = build_catalog_prompt({'model_type': model, 'use_case': destination, 'skin_tone': 'Deep'})
                self.assertIn('\nMODEL:\n', prompt)
                self.assertIn('never held, lifted or presented', prompt)
                self.assertIn('through its existing bail', prompt)
                self.assertIn('No other jewellery', prompt)
                self.assertIn('skin tone Deep', prompt)
                self.assertIn('no whitening', prompt)
                self.assertIn('visible pores', prompt)
                self.assertIn('never through the face, hands or the piece', prompt)
                self.assertIn('soft highlight roll-off', prompt)
                self.assertIn('- Pose: ', prompt)
                # The old fixed full-head framing and sideways gaze are gone.
                self.assertNotIn('entire head', prompt)
                self.assertNotIn('off-camera gaze', prompt)
        modern = build_catalog_prompt({'model_type': 'Female', 'outfit': 'Modern'})
        self.assertIn('- Outfit: Modern: ', modern)
        self.assertNotIn('- Outfit: Traditional', modern)
        product = build_catalog_prompt({'model_type': 'Product only'})
        self.assertNotIn('\nMODEL:\n', product)
        self.assertNotIn('- Pose: ', product)
        self.assertNotIn('Real skin', product)

    async def test_optional_wishes_are_saved_and_reach_prompt(self):
        from app.supabase_backend import get_files
        for model in ('Product only', 'Female', 'Male'):
            response = await self.submit({'preferences': json.dumps({'model_type': model, 'use_case': 'Instagram post', 'notes': '  Bengali festive styling; soft light  '})})
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()['job_id']
            await self.run_job(job_id)
            self.assertEqual(self.worker.get_job_data(job_id)[1]['notes'], 'Bengali festive styling; soft light')
            if hasattr(self, 'objects'):
                files = get_files()
                prompt = files.read(files.location(self.user.uid, job_id, 'prompt.txt')).decode()
            else:
                prompt = (self.worker.GENERATED_DIR / f'{job_id}.txt').read_text(encoding='utf-8')
            self.assertIn('Bengali festive styling; soft light', prompt)
            self.assertIn('it never changes PRODUCT', prompt)
        for notes in ('x' * 101, ['invalid']):
            response = await self.submit({'preferences': json.dumps({'notes': notes})})
            self.assertEqual(response.status_code, 422)
        from app.services.preferences import CatalogPreferences
        self.assertNotIn('notes', CatalogPreferences(notes='   ').for_generation())

    async def test_product_only_removes_hidden_model_answers(self):
        preferences = {'model_type': 'Product only', 'background': 'Warm sand', 'age_range': 'Mature adult', 'outfit': 'Formal'}
        response = await self.submit({'preferences': json.dumps(preferences)})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.worker.get_job_data(response.json()['job_id'])[1], {'model_type': 'Product only', 'background': 'Warm sand'})

    async def test_bad_preferences_do_not_create_jobs(self):
        for preferences in ['not-json', 'null', '[]', '{"model_type":"Child"}', '{"background":"unexpected"}', '{"outfit":"Custom"}', '{"extra":"ignored?"}']:
            response = await self.submit({'preferences': preferences})
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual((await self.submit({'style': 'invalid'})).status_code, 400)
        self.assertTrue(self.worker.job_queue.empty())
        self.assertEqual(list(self.main.UPLOAD_DIR.iterdir()), [])

    async def test_upload_validation(self):
        for contents, content_type, expected in [(b'', 'image/png', 400), (b'not an image', 'image/png', 400), (self.image, 'text/plain', 400), (b'x' * (self.main.MAX_FILE_SIZE + 1), 'image/png', 413)]:
            response = await self.client.post('/jobs', files={'image': ('photo.png', contents, content_type)})
            self.assertEqual(response.status_code, expected, response.text)

    async def test_webp_upload_is_accepted_and_stored_as_png(self):
        with BytesIO() as buffer:
            Image.new('RGB', (16, 16), 'gold').save(buffer, format='WEBP')
            response = await self.client.post('/jobs', files={'image': ('photo.webp', buffer.getvalue(), 'image/webp')})
        self.assertLess(response.status_code, 300, response.text)
        source = await self.client.get(f"/jobs/{response.json()['job_id']}/source")
        with Image.open(BytesIO(source.content)) as image:
            self.assertEqual((image.format, image.size), ('PNG', (16, 16)))

    async def test_upload_checks_the_real_format_not_only_the_content_type(self):
        with BytesIO() as buffer:
            Image.new('RGB', (16, 16)).save(buffer, format='GIF')
            response = await self.client.post('/jobs', files={'image': ('photo.png', buffer.getvalue(), 'image/png')})
        self.assertEqual(response.status_code, 400, response.text)
        self.assertIn('JPG or PNG', response.json()['detail'])
        response = await self.client.post('/jobs', files={'image': ('photo.gif', self.image, 'image/gif')})
        self.assertEqual(response.status_code, 400, response.text)

    async def test_source_recovery_and_completed_result(self):
        response = await self.submit()
        job_id = response.json()['job_id']
        source = await self.client.get(f'/jobs/{job_id}/source')
        self.assertEqual(source.status_code, 200)
        with Image.open(BytesIO(source.content)) as image:
            self.assertEqual(image.size, (16, 16))

        def fake_generate(input_path, output_path, preferences):
            self.assertTrue(Path(input_path).is_file())
            Path(output_path).parent.mkdir(exist_ok=True)
            Path(output_path).write_bytes(self.image)

        with patch.object(self.worker, 'MOCK_GENERATION', False), patch.object(self.worker, 'generate_catalog_image', fake_generate):
            await self.run_job(job_id)
        self.assertEqual((await self.client.get(f'/jobs/{job_id}')).json()['status'], 'completed')
        self.assertEqual((await self.client.get(f'/jobs/{job_id}/result')).content, self.image)
        self.assertEqual((await self.client.get('/jobs/missing/source')).status_code, 404)
        Path(self.worker.get_job_data(job_id)[0]).unlink()
        self.assertEqual((await self.client.get(f'/jobs/{job_id}/source')).status_code, 404)

    async def test_worker_failure_is_terminal(self):
        job_id = (await self.submit()).json()['job_id']
        with patch.object(self.worker, 'MOCK_GENERATION', False), patch.object(self.worker, 'generate_catalog_image', side_effect=RuntimeError('provider unavailable')):
            await self.run_job(job_id)
        self.assertEqual((await self.client.get(f'/jobs/{job_id}')).json()['status'], 'failed')

    async def test_provider_rate_limit_status_is_private_and_safe(self):
        from openai import RateLimitError
        job_id = (await self.submit()).json()['job_id']
        error = RateLimitError('private diagnostic', response=httpx.Response(429,
            request=httpx.Request('POST', 'https://provider.invalid'), headers={'Retry-After': '60'}),
            body={'code': 'rate_limit_exceeded', 'type': 'rate_limit_error'})
        with patch.object(self.worker, 'MOCK_GENERATION', False), patch.object(self.worker, 'generate_catalog_image', side_effect=error):
            await self.run_job(job_id)
        response = await self.client.get('/jobs/' + job_id)
        self.assertEqual(response.json()['status'], 'queued')
        self.assertIn('automatically', response.json()['message'])
        self.assertGreater(response.json()['retry_after'], 0)
        self.assertIn('no-store', response.headers['cache-control'])
        self.assertNotIn('private diagnostic', response.text)
        self.assertNotIn('lease_token', response.text)
        history = (await self.client.get('/jobs')).json()
        self.assertEqual(history[0]['message'], response.json()['message'])
        self.user = self.AuthUser(uid='seller-b', email_verified=True)
        self.assertEqual((await self.client.get('/jobs/' + job_id)).status_code, 404)

    async def test_background_generation_keeps_api_responsive(self):
        from threading import Event
        started, release = Event(), Event()
        job_id = (await self.submit()).json()['job_id']
        def slow_provider(source, output, preferences):
            started.set()
            if not release.wait(5):
                raise RuntimeError('Fixture timed out')
            Path(output).write_bytes(self.image)
        with patch.object(self.worker, 'MOCK_GENERATION', False), patch.object(self.worker, 'generate_catalog_image', slow_provider):
            task = asyncio.create_task(self.run_job(job_id))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 3))
                self.assertEqual((await asyncio.wait_for(self.client.get('/health'), 1)).json(), {'status': 'ok'})
                self.assertEqual((await self.client.get('/jobs/' + job_id)).json()['status'], 'processing')
            finally:
                release.set()
                await task
        self.assertEqual((await self.client.get('/jobs/' + job_id)).json()['status'], 'completed')

    async def test_whatsapp_mock_still_creates_product_job(self):
        prefix = '/webhooks/whatsapp/mock'
        session_id = (await self.client.post(f'{prefix}/start')).json()['session_id']
        response = await self.client.post(f'{prefix}/{session_id}/photo', files={'image': ('photo.png', self.image, 'image/png')})
        self.assertEqual(response.status_code, 200, response.text)
        for answer in ['Product only', 'Young adult', 'Choose for me', 'Traditional', 'Minimal']:
            response = await self.client.post(f'{prefix}/{session_id}/message', json={'message': answer})
            self.assertEqual(response.status_code, 200, response.text)
        response = await self.client.post(f'{prefix}/{session_id}/create-job')
        self.assertEqual(response.status_code, 201, response.text)
        job_id = response.json()['job_id']
        await self.run_job(job_id)
        prompt = (self.worker.GENERATED_DIR / f'{job_id}.txt').read_text()
        self.assertIn('- Setting: Minimal: ', prompt)
        self.assertNotIn('\nMODEL:\n', prompt)

    async def test_anonymous_requests_are_denied(self):
        self.main.app.dependency_overrides.clear()
        for path in ['/me', '/jobs', '/jobs/history', '/jobs/unknown', '/jobs/unknown/source', '/jobs/unknown/result']:
            response = await self.client.get(path)
            self.assertEqual(response.status_code, 401, response.text)
        self.assertEqual((await self.submit()).status_code, 401)
        self.assertEqual((await self.client.post('/webhooks/whatsapp/mock/start')).status_code, 401)
        self.assertEqual((await self.client.get('/health')).status_code, 200)

    async def test_user_cannot_access_another_users_jobs(self):
        job_id = (await self.submit()).json()['job_id']
        owner_history = await self.client.get('/jobs')
        self.assertEqual(owner_history.json()[0]['job_id'], job_id)
        self.assertEqual(owner_history.headers['cache-control'], 'private, no-store')
        self.user = self.AuthUser(uid='seller-b', email='b@example.com', email_verified=True)
        self.assertEqual((await self.client.get('/jobs')).json(), [])
        for suffix in ['', '/source', '/result']:
            response = await self.client.get(f'/jobs/{job_id}{suffix}')
            self.assertEqual(response.status_code, 404, response.text)

    def seed_creations(self, records):
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.main.DB_PATH)) as connection, connection:
            connection.executemany(
                "INSERT INTO jobs(job_id, owner_id, deleted_at, created_at, status, image_path)"
                " VALUES (?, ?, ?, ?, ?, '')",
                [(*record, 'completed')[:5] for record in records],
            )

    async def test_failed_requests_have_their_own_history_view(self):
        later = '2026-01-02T00:00:00+00:00'
        self.seed_creations([
            ('done', 'seller-a', 0, '2026-01-01T00:00:01+00:00'),
            ('failed-first', 'seller-a', 0, '2026-01-01T00:00:02+00:00', 'failed'),
            ('preview', 'seller-a', 0, '2026-01-01T00:00:03+00:00', 'mock_completed'),
            ('deleted-failed', 'seller-a', 1, later, 'failed'),
            ('other-failed', 'seller-b', 0, later, 'failed'),
        ] + [(f'failed-{index:02}', 'seller-a', 0, later, 'failed') for index in range(25)])
        creations = await self.client.get('/jobs/history')
        self.assertEqual([row['job_id'] for row in creations.json()['jobs']], ['preview', 'done'])
        self.assertEqual((await self.client.get('/jobs/history', params={'view': 'creations'})).json(), creations.json())
        response = await self.client.get('/jobs/history', params={'view': 'failed'})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'private, no-store')
        page = response.json()
        shown = [row['job_id'] for row in page['jobs']]
        self.assertEqual(shown, [f'failed-{index:02}' for index in range(24, 0, -1)])
        page = (await self.client.get('/jobs/history', params={'view': 'failed', 'cursor': page['next_cursor']})).json()
        shown += [row['job_id'] for row in page['jobs']]
        self.assertEqual(shown[-2:], ['failed-00', 'failed-first'])
        self.assertIsNone(page['next_cursor'])
        self.assertEqual((await self.client.get('/jobs/history', params={'view': 'everything'})).status_code, 422)
        self.user = self.AuthUser(uid='seller-b', email_verified=True)
        self.assertEqual([row['job_id'] for row in (await self.client.get('/jobs/history', params={'view': 'failed'})).json()['jobs']], ['other-failed'])
        self.assertEqual((await self.client.get('/jobs/history')).json()['jobs'], [])

    async def test_recent_creations_paginate_without_a_total_cap(self):
        timestamp = '2026-01-01T00:00:00+00:00'
        ids = [f'creation-{index:03}' for index in range(105)]
        self.seed_creations([(job_id, 'seller-a', 0, timestamp) for job_id in ids] + [
            ('other-creation', 'seller-b', 0, timestamp),
            ('hidden-creation', 'seller-a', 1, timestamp),
            ('imported-creation', 'seller-a', 0, ''),
        ])
        expected = list(reversed(ids)) + ['imported-creation']
        response = await self.client.get('/jobs/history')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'private, no-store')
        page = response.json()
        displayed = [record['job_id'] for record in page['jobs']]
        self.assertEqual(displayed, expected[:24])
        first_cursor = page['next_cursor']
        self.assertTrue(first_cursor)
        self.assertEqual((await self.client.delete(f'/jobs/{displayed[-1]}')).status_code, 204)
        self.seed_creations([('new-creation', 'seller-a', 0, '2026-01-02T00:00:00+00:00')])
        for _ in range(4):
            response = await self.client.get('/jobs/history', params={'cursor': page['next_cursor']})
            self.assertEqual(response.status_code, 200, response.text)
            page = response.json()
            displayed.extend(record['job_id'] for record in page['jobs'])
        self.assertIsNone(page['next_cursor'])
        self.assertEqual(displayed, expected)
        self.assertEqual(len((await self.client.get('/jobs')).json()), 12)
        self.assertEqual((await self.client.get('/jobs/history', params={'cursor': 'invalid!'})).status_code, 400)
        self.user = self.AuthUser(uid='seller-b', email_verified=True)
        self.assertEqual([row['job_id'] for row in (await self.client.get('/jobs/history')).json()['jobs']], ['other-creation'])
        self.assertEqual((await self.client.get('/jobs/history', params={'cursor': first_cursor})).json()['jobs'], [])

    async def test_unverified_email_cannot_use_generation(self):
        self.user = self.AuthUser(uid='unverified', email='new@example.com')
        self.assertEqual((await self.client.get('/me')).status_code, 200)
        self.assertEqual((await self.client.get('/jobs')).status_code, 403)
        self.assertEqual((await self.submit()).status_code, 403)
        self.assertTrue(self.worker.job_queue.empty())

    async def test_phone_account_can_use_generation(self):
        self.user = self.AuthUser(uid='phone-user', phone='+919876543210')
        response = await self.submit()
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual((await self.client.get('/me')).json()['phone'], '+919876543210')

    async def test_profiles_are_account_scoped(self):
        response = await self.client.put('/me', json={'name': 'Alice', 'business': 'Alice Jewels'})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['email'], 'a@example.com')
        self.user = self.AuthUser(uid='seller-b', email='b@example.com', email_verified=True)
        self.assertNotEqual((await self.client.get('/me')).json()['name'], 'Alice')
        await self.client.put('/me', json={'name': 'Bob', 'business': 'Bob Jewels'})
        self.user = self.AuthUser(uid='seller-a', email='a@example.com', email_verified=True)
        self.assertEqual((await self.client.get('/me')).json()['business'], 'Alice Jewels')
        self.assertEqual((await self.client.put('/me', json={'name': 'x' * 81, 'business': ''})).status_code, 422)

    async def test_legacy_jobs_are_preserved_but_not_assigned_to_a_signin(self):
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.main.DB_PATH)) as conn, conn:
            conn.execute('DROP TABLE jobs')
            conn.execute('CREATE TABLE jobs (job_id TEXT PRIMARY KEY, status TEXT NOT NULL, image_path TEXT NOT NULL)')
            conn.execute("INSERT INTO jobs VALUES ('legacy', 'completed', 'legacy.png')")
        self.main.init_db()
        self.main.init_db()
        with closing(sqlite3.connect(self.main.DB_PATH)) as conn:
            row = conn.execute('SELECT job_id, status, image_path, owner_id FROM jobs').fetchone()
            self.assertEqual(row, ('legacy', 'completed', 'legacy.png', None))
        self.assertEqual((await self.client.get('/jobs')).json(), [])
        self.assertEqual((await self.client.get('/jobs/legacy')).status_code, 404)

    async def test_mock_sessions_are_private_and_disabled_in_production(self):
        prefix = '/webhooks/whatsapp/mock'
        session_id = (await self.client.post(f'{prefix}/start')).json()['session_id']
        self.user = self.AuthUser(uid='seller-b', email_verified=True)
        self.assertEqual((await self.client.get(f'{prefix}/{session_id}')).status_code, 404)
        self.assertEqual((await self.client.post(f'{prefix}/{session_id}/create-job')).status_code, 404)
        self.assertEqual((await self.client.post(f'{prefix}/{session_id}/message', json={'message': 'Female'})).status_code, 404)
        with patch.dict(os.environ, {'APP_ENV': 'production'}):
            self.assertEqual((await self.client.post(f'{prefix}/start')).status_code, 404)

    async def test_tokens_are_verified_by_firebase_not_decoded_without_validation(self):
        from app import auth as auth_module
        self.main.app.dependency_overrides.clear()
        claims = {'uid': 'firebase-user', 'email': 'verified@example.com', 'email_verified': True}
        with patch.object(auth_module, 'firebase_app', return_value='app'), patch.object(auth_module.auth, 'verify_id_token', return_value=claims) as verify:
            response = await self.client.get('/me', headers={'Authorization': 'Bearer signed-token'})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['uid'], 'firebase-user')
            verify.assert_called_once_with('signed-token', app='app', check_revoked=True, clock_skew_seconds=30)
        for error in [ValueError('bad signature'), auth_module.auth.RevokedIdTokenError('revoked'), auth_module.auth.UserDisabledError('disabled')]:
            with patch.object(auth_module, 'firebase_app', return_value='app'), patch.object(auth_module.auth, 'verify_id_token', side_effect=error):
                self.assertEqual((await self.client.get('/jobs', headers={'Authorization': 'Bearer invalid'})).status_code, 401)

    async def test_missing_auth_config_fails_closed(self):
        from app import auth as auth_module
        self.main.app.dependency_overrides.clear()
        auth_module.firebase_app.cache_clear()
        try:
            with patch.dict(os.environ, {'FIREBASE_PROJECT_ID': ''}):
                response = await self.client.get('/jobs', headers={'Authorization': 'Bearer token'})
                self.assertEqual(response.status_code, 503, response.text)
        finally:
            auth_module.firebase_app.cache_clear()

    async def test_production_rejects_emulator_configuration(self):
        from app import auth as auth_module
        self.main.app.dependency_overrides.clear()
        auth_module.firebase_app.cache_clear()
        try:
            with patch.dict(os.environ, {
                'APP_ENV': 'production', 'FIREBASE_PROJECT_ID': 'demo-jewel-studio',
                'FIREBASE_AUTH_EMULATOR_HOST': '127.0.0.1:9099',
            }):
                response = await self.client.get('/jobs', headers={'Authorization': 'Bearer test-token'})
                self.assertEqual(response.status_code, 503, response.text)
        finally:
            auth_module.firebase_app.cache_clear()

    async def test_idempotent_submission_and_changed_request_rejection(self):
        headers = {'Idempotency-Key': 'request-reference-12345'}
        async def post(data=None):
            return await self.client.post('/jobs', headers=headers, data=data or {}, files={'image': ('photo.png', self.image, 'image/png')})
        first = await post()
        second = await post()
        self.assertEqual(first.status_code, 202, first.text)
        self.assertEqual(second.json()['job_id'], first.json()['job_id'])
        self.assertEqual(len((await self.client.get('/jobs')).json()), 1)
        self.assertEqual((await post({'style': 'sand'})).status_code, 409)
        self.user = self.AuthUser(uid='seller-b', email_verified=True)
        third = await post()
        self.assertEqual(third.status_code, 202, third.text)
        self.assertNotEqual(third.json()['job_id'], first.json()['job_id'])

    async def test_private_wallet_and_public_plans(self):
        first = await self.client.get('/wallet')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()['balance'], 10)
        self.assertEqual(first.headers['cache-control'], 'private, no-store')
        self.assertEqual(len((await self.client.get('/wallet')).json()['entries']), 1)
        self.user = self.AuthUser(uid='seller-b', email_verified=True)
        self.assertEqual((await self.client.get('/wallet?owner_id=seller-a')).json()['balance'], 10)
        self.assertEqual((await self.client.post('/wallet', json={'balance': 999})).status_code, 405)
        self.main.app.dependency_overrides[self.require_user] = lambda: None
        self.main.app.dependency_overrides.clear()
        self.assertEqual((await self.client.get('/wallet')).status_code, 401)
        plans = (await self.client.get('/plans')).json()
        self.assertFalse(plans['checkout_enabled'])
        self.assertEqual([(p['price'], p['credits']) for p in plans['plans']], [(99, 10), (999, 120), (9999, 1300)])

    async def test_daily_quotas_can_be_disabled_without_disabling_active_limit(self):
        from app.job_policy import PilotLimits
        with patch.dict(os.environ, {'DAILY_USER_LIMIT': '0', 'DAILY_GLOBAL_LIMIT': '0'}):
            limits = PilotLimits.from_env()
            self.assertIsNone(limits.rpc_values()['p_daily_user'])
            self.assertIsNone(limits.rpc_values()['p_daily_global'])
            for _ in range(6):
                response = await self.submit()
                self.assertEqual(response.status_code, 202, response.text)
            with patch.dict(os.environ, {'ACTIVE_USER_LIMIT': '1'}):
                self.assertEqual((await self.submit()).status_code, 429)

    async def test_daily_and_global_quotas_are_enforced(self):
        with patch.dict(os.environ, {'DAILY_USER_LIMIT': '2', 'DAILY_GLOBAL_LIMIT': '2'}):
            self.assertEqual((await self.submit()).status_code, 202)
            self.assertEqual((await self.submit()).status_code, 202)
            self.assertEqual((await self.submit()).status_code, 429)
            self.user = self.AuthUser(uid='seller-b', email_verified=True)
            self.assertEqual((await self.submit()).status_code, 429)

    async def test_active_limit_and_invitation_are_server_enforced(self):
        with patch.dict(os.environ, {'PILOT_ALLOWED_UIDS': 'someone-else'}):
            self.assertEqual((await self.submit()).status_code, 403)
        with patch.dict(os.environ, {'ACTIVE_USER_LIMIT': '1'}):
            self.assertEqual((await self.submit()).status_code, 202)
            self.assertEqual((await self.submit()).status_code, 429)

    async def test_jobs_recover_without_memory_queue_and_reject_stale_workers(self):
        job_id = (await self.submit()).json()['job_id']
        await self.worker.job_queue.get()
        self.worker.job_queue.task_done()
        repository = self.main.get_repository(self.main.DB_PATH)
        first = repository.claim_job(job_id, lease_seconds=-2)
        second = repository.claim_job(job_id)
        self.assertIsNotNone(second)
        self.assertNotEqual(first['lease_token'], second['lease_token'])
        self.assertFalse(repository.finish_job(job_id, first['lease_token'], 'completed'))
        self.assertTrue(repository.finish_job(job_id, second['lease_token'], 'mock_completed'))
        another = (await self.submit()).json()['job_id']
        await self.worker.process_job()
        self.assertEqual((await self.client.get(f'/jobs/{another}')).json()['status'], 'mock_completed')

    async def test_delete_is_owner_scoped_and_cleanup_removes_files(self):
        from app import maintenance
        from app.supabase_backend import get_files
        with patch('time.time', return_value=time.time() - 45 * 86400):
            job_id = (await self.submit()).json()['job_id']
        self.assertEqual((await self.client.delete(f'/jobs/{job_id}')).status_code, 409)
        await self.run_job(job_id)
        self.user = self.AuthUser(uid='seller-b', email_verified=True)
        self.assertEqual((await self.client.delete(f'/jobs/{job_id}')).status_code, 404)
        self.user = self.AuthUser(uid='seller-a', email_verified=True)
        files = get_files(self.main.UPLOAD_DIR, self.worker.GENERATED_DIR)
        with patch.object(maintenance, 'get_files', return_value=files), patch.dict(os.environ, {'IMAGE_RETENTION_DAYS': '30', 'PUBLIC_DEMO_MODE': '0'}):
            self.assertEqual(maintenance.cleanup_once(self.main.DB_PATH), 0)
        self.assertEqual((await self.client.get(f'/jobs/{job_id}/source')).status_code, 200)
        self.assertEqual((await self.client.delete(f'/jobs/{job_id}')).status_code, 204)
        self.assertEqual((await self.client.get(f'/jobs/{job_id}/source')).status_code, 404)
        self.assertEqual((await self.client.get('/jobs')).json(), [])
        with patch.object(maintenance, 'get_files', return_value=files):
            self.assertEqual(maintenance.cleanup_once(self.main.DB_PATH), 1)
            self.assertEqual(maintenance.cleanup_once(self.main.DB_PATH), 0)
        job = self.main.get_repository(self.main.DB_PATH).get_job(job_id)
        self.assertEqual(job['image_path'], '')
        self.assertEqual(job['preferences_json'], '{}')

    async def test_interrupted_real_claim_is_not_replayed(self):
        with patch.object(self.worker, 'MOCK_GENERATION', False):
            job_id = (await self.submit()).json()['job_id']
        repository = self.main.get_repository(self.main.DB_PATH)
        self.assertIsNotNone(repository.claim_job(job_id, lease_seconds=-2))
        with patch.object(self.worker, 'generate_catalog_image') as provider:
            await self.worker.process_job(job_id)
            provider.assert_not_called()
        self.assertEqual((await self.client.get(f'/jobs/{job_id}')).json()['status'], 'failed')

    async def test_image_use_replaces_background_and_reaches_prompt(self):
        for use_case in ('Product catalog', 'Instagram post', 'WhatsApp sharing'):
            response = await self.submit({'preferences': json.dumps({'model_type': 'Product only', 'use_case': use_case})})
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()['job_id']
            preferences = self.worker.get_job_data(job_id)[1]
            self.assertEqual(preferences, {'model_type': 'Product only', 'use_case': use_case})
            from app.services.prompt_builder import build_catalog_prompt
            self.assertIn('- Use: ' + use_case, build_catalog_prompt(preferences))
            await self.run_job(job_id)
        invalid = await self.submit({'preferences': json.dumps({'use_case': 'unsupported destination'})})
        self.assertEqual(invalid.status_code, 422)


    async def test_celery_broker_outage_returns_accepted_and_keeps_owner_scoped_job(self):
        with patch.dict(os.environ, {'JOB_EXECUTOR': 'celery', 'CELERY_BROKER_URL': 'redis://127.0.0.1:6399/0'}):
            from app.celery_app import celery_app
            with patch.object(celery_app, 'send_task', side_effect=ConnectionError('broker offline')):
                with self.assertLogs('app.job_dispatch', level='WARNING'):
                    response = await self.submit()
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()['job_id']
            self.assertTrue(self.worker.job_queue.empty())
            job = self.main.get_repository(self.main.DB_PATH).get_job(job_id, self.user.uid)
            self.assertTrue(job['source_ready'])
            self.assertEqual(job['status'], 'received')
            self.assertEqual((await self.client.get('/jobs/' + job_id)).status_code, 200)
            await self.worker.process_job(job_id)
            self.assertEqual((await self.client.get('/jobs/' + job_id)).json()['status'], 'mock_completed')


    async def submit_batch(self, photos=None, key='batch-request-00000001', files=None):
        photos = photos or [{'outputs': [{'model_type': 'Product only'}, {'model_type': 'Product only', 'shot_type': 'Close-up'},
                                         {'model_type': 'Female', 'age_range': '35-40', 'skin_tone': 'Deep', 'outfit': 'Modern'}]},
                            {'outputs': [{'model_type': 'Male', 'use_case': 'WhatsApp sharing'}]}]
        return await self.client.post('/batches', headers={'Idempotency-Key': key},
            data={'brief': json.dumps({'photos': photos})},
            files=files or [('images', ('one.png', self.image, 'image/png')), ('images', ('two.png', self.image, 'image/png'))])

    async def test_bulk_photos_have_independent_preferences_and_all_outputs_finish(self):
        response = await self.submit_batch()
        self.assertEqual(response.status_code, 202, response.text)
        batch = response.json()
        self.assertTrue(batch['upload_complete'])
        self.assertEqual(len(batch['jobs']), 4)
        self.assertEqual([job['filename'] for job in batch['jobs']], ['one.png', 'one.png', 'one.png', 'two.png'])
        first, closeup, female, male = batch['jobs']
        self.assertNotIn('age_range', first['preferences'])
        self.assertEqual(closeup['preferences']['shot_type'], 'Close-up')
        self.assertEqual(female['preferences']['skin_tone'], 'Deep')
        self.assertEqual(male['preferences']['use_case'], 'WhatsApp sharing')
        repository = self.main.get_repository(self.main.DB_PATH)
        self.assertEqual(repository.get_job(first['job_id'])['image_path'], repository.get_job(closeup['job_id'])['image_path'])
        for job in batch['jobs']:
            await self.run_job(job['job_id'])
        tracked = await self.client.get('/batches/' + batch['batch_id'])
        self.assertEqual(tracked.headers['cache-control'], 'private, no-store')
        self.assertTrue(all(job['status'] == 'mock_completed' for job in tracked.json()['jobs']))
        # The original remains available through the existing owner-scoped path.
        self.assertEqual((await self.client.get('/jobs/' + first['job_id'] + '/source')).status_code, 200)

    async def test_surprise_me_needs_only_the_piece_and_photo_size(self):
        from app.supabase_backend import get_files
        source = [('images', ('necklace.png', self.image, 'image/png'))]
        surprise = {'jewellery_type': 'Necklace', 'shot_style': 'Surprise me', 'export_preset': 'Instagram Post',
                    'creative_direction': 'surprise'}
        for invalid in ([{**surprise, 'export_preset': None}], [{**surprise, 'creative_direction': 'guided'}],
                        [{**surprise, 'model_type': 'Female'}], [{**surprise, 'surprise_concept': 'forged'}],
                        [surprise, {**surprise, 'shot_style': 'Studio', 'creative_direction': 'guided'}]):
            rejected = await self.submit_batch([{'outputs': invalid}], files=source)
            self.assertEqual(rejected.status_code, 422, rejected.text)
        response = await self.submit_batch([{'outputs': [{**surprise, 'notes': 'ignored', 'background': 'Wedding'}]}], files=source)
        self.assertEqual(response.status_code, 202, response.text)
        [job] = response.json()['jobs']
        self.assertEqual(job['preferences'], surprise)
        await self.run_job(job['job_id'])
        files = get_files(self.main.UPLOAD_DIR, self.worker.GENERATED_DIR)
        prompt = files.read(files.location(self.user.uid, job['job_id'], 'prompt.txt')).decode()
        for detail in ('Surprise me: the customer chose only the piece and the photo size', 'First study the piece',
                       'Instagram Post, 1:1 square', 'PRODUCT (never change)', 'IF A MODEL WEARS IT'):
            self.assertIn(detail, prompt)
        for line in ('- Setting:', '- Outfit', '- Model:', 'ignored'):
            self.assertNotIn(line, prompt)

    async def test_studio_creative_wishes_persist_per_output_and_reach_worker(self):
        from app.supabase_backend import get_files
        source = [('images', ('ring.png', self.image, 'image/png'))]
        base = {'jewellery_type': 'Ring', 'export_preset': 'Instagram Story'}
        guided = {**base, 'shot_style': 'Studio', 'wish_presets': ['soft_daylight', 'minimal_studio']}
        creative = {**base, 'shot_style': 'Modern Wear', 'model_type': 'Female', 'age_range': '40-50',
                    'skin_tone': 'Deep', 'background': 'Luxury studio', 'outfit': 'Formal',
                    'wish_presets': ['underwater', 'dramatic_shadows'], 'notes': '  Keep the stones easy to see.  ',
                    'creative_direction': 'surprise'}
        for invalid_ideas in (['unsupported'], ['soft_daylight', 'dramatic_shadows'], ['natural_pose']):
            invalid = await self.submit_batch([{'outputs': [{**guided, 'wish_presets': invalid_ideas}]}], files=source)
            self.assertEqual(invalid.status_code, 422, invalid.text)
        response = await self.submit_batch([{'outputs': [guided, creative]}], files=source)
        self.assertEqual(response.status_code, 202, response.text)
        batch = response.json()
        self.assertEqual(len(batch['jobs']), 2)
        files = get_files(self.main.UPLOAD_DIR, self.worker.GENERATED_DIR)
        prompts = []
        for job in batch['jobs']:
            await self.run_job(job['job_id'])
            prompts.append(files.read(files.location(self.user.uid, job['job_id'], 'prompt.txt')).decode())
        standard_prompt, surprise_prompt = prompts
        self.assertIn('Studio product photograph', standard_prompt)
        self.assertIn('- Light: Soft daylight', standard_prompt)
        self.assertIn('- Setting: Minimal studio', standard_prompt)
        self.assertIn('Product only: no people', standard_prompt)
        self.assertNotIn('Surprise me', standard_prompt)
        for detail in ('Surprise me', 'model fully submerged', 'adult Indian Female model', '40-50',
                       'skin tone Deep', 'ring finger (fourth finger)', 'Instagram Story',
                       'PRODUCT (never change)', 'Keep the stones easy to see.', '- Light: Dramatic shadows'):
            self.assertIn(detail, surprise_prompt)
        for guided_rule in ('Contemporary fashion editorial', '- Setting: Luxury studio', '- Outfit: Formal', 'Light and mood'):
            self.assertNotIn(guided_rule, surprise_prompt)
        reopened = (await self.client.get('/batches/' + batch['batch_id'])).json()['jobs']
        self.assertTrue(all(job['status'] == 'mock_completed' for job in reopened))
        self.assertEqual(reopened[1]['preferences']['wish_presets'], creative['wish_presets'])
        self.assertEqual(reopened[1]['preferences']['creative_direction'], 'surprise')
        self.assertEqual(reopened[1]['preferences']['notes'], 'Keep the stones easy to see.')

    async def test_bulk_idempotency_is_owned_and_changed_brief_is_rejected(self):
        first = await self.submit_batch()
        repeated = await self.submit_batch()
        self.assertEqual([job['job_id'] for job in repeated.json()['jobs']], [job['job_id'] for job in first.json()['jobs']])
        different = [{'outputs': [{'model_type': 'Female'}]}, {'outputs': [{'model_type': 'Male'}]}]
        self.assertEqual((await self.submit_batch(different)).status_code, 409)
        self.user = self.AuthUser(uid='seller-b', email_verified=True)
        self.assertEqual((await self.client.get('/batches/' + first.json()['batch_id'])).status_code, 404)
        second = await self.submit_batch()
        self.assertEqual(second.status_code, 202, second.text)
        self.assertNotEqual(second.json()['jobs'][0]['job_id'], first.json()['jobs'][0]['job_id'])

    async def test_bulk_bad_file_or_brief_creates_no_jobs(self):
        files = [('images', ('valid.png', self.image, 'image/png')), ('images', ('bad.png', b'bad bytes', 'image/png'))]
        self.assertEqual((await self.submit_batch(files=files)).status_code, 400)
        invalid = [{'outputs': [{'model_type': 'Female', 'shot_type': 'Close-up'}]}, {'outputs': [{'model_type': 'Male'}]}]
        self.assertEqual((await self.submit_batch(invalid)).status_code, 422)
        duplicate = [{'outputs': [{'model_type': 'Product only'}, {'model_type': 'Product only'}]}, {'outputs': [{'model_type': 'Male'}]}]
        self.assertEqual((await self.submit_batch(duplicate)).status_code, 422)
        self.assertEqual((await self.submit_batch([{'outputs': [{'model_type': 'Male'}]}])).status_code, 422)
        self.assertEqual((await self.client.get('/jobs')).json(), [])

    async def test_bulk_checks_full_daily_cost_and_counts_batch_as_one_active_request(self):
        with patch.dict(os.environ, {'DAILY_USER_LIMIT': '3'}):
            self.assertEqual((await self.submit_batch()).status_code, 429)
        self.assertEqual((await self.client.get('/jobs')).json(), [])
        with patch.dict(os.environ, {'ACTIVE_USER_LIMIT': '1', 'SUBMISSION_INTERVAL_SECONDS': '0'}):
            first = await self.submit_batch()
            self.assertEqual(first.status_code, 202, first.text)
            self.assertEqual((await self.submit_batch(key='batch-request-00000002')).status_code, 429)
            self.assertEqual((await self.submit()).status_code, 429)
            with patch.dict(os.environ, {'ACTIVE_USER_LIMIT': '2'}):
                self.assertEqual((await self.submit_batch(key='batch-request-00000002')).status_code, 202)

    async def test_closeup_single_job_persists_specific_prompt_without_model_answers(self):
        response = await self.submit({'preferences': json.dumps({'model_type': 'Product only', 'shot_type': 'Close-up', 'use_case': 'Product catalog'})})
        self.assertEqual(response.status_code, 202, response.text)
        preferences = self.worker.get_job_data(response.json()['job_id'])[1]
        from app.services.prompt_builder import build_catalog_prompt
        self.assertIn('- Shot: Product close-up. Macro detail', build_catalog_prompt(preferences))
        self.assertNotIn('age_range', preferences)
        await self.run_job(response.json()['job_id'])


    async def test_bulk_interrupted_source_upload_retries_same_batch_and_can_cancel_unstarted(self):
        from app.supabase_backend import DataStoreError, get_files
        files = get_files(self.main.UPLOAD_DIR, self.worker.GENERATED_DIR)
        save = files.save_source
        calls = 0
        def interrupted(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise DataStoreError('Storage interrupted.')
            return save(*args)
        with patch('app.routers.batches.get_files', return_value=files), patch.object(files, 'save_source', side_effect=interrupted):
            response = await self.submit_batch()
        self.assertEqual(response.status_code, 503, response.text)
        tracked = (await self.client.get('/batches/batch-request-00000001')).json()
        self.assertFalse(tracked['upload_complete'])
        ids = [job['job_id'] for job in tracked['jobs']]
        self.assertTrue(self.worker.job_queue.empty())
        retried = await self.submit_batch()
        self.assertEqual(retried.status_code, 202, retried.text)
        self.assertTrue(retried.json()['upload_complete'])
        self.assertEqual([job['job_id'] for job in retried.json()['jobs']], ids)
        # Successfully activated work must not be cancelled as an incomplete upload.
        self.assertEqual((await self.client.delete('/batches/batch-request-00000001')).status_code, 409)
        with patch('app.routers.batches.get_files', return_value=files), patch.object(files, 'save_source', side_effect=DataStoreError('offline')):
            self.assertEqual((await self.submit_batch(key='batch-request-00000002')).status_code, 503)
        cancelled = await self.client.delete('/batches/batch-request-00000002')
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        self.assertTrue(all(job['status'] == 'failed' for job in cancelled.json()['jobs']))
        self.assertEqual((await self.client.delete('/batches/batch-request-00000002')).status_code, 200)


    async def test_bulk_stale_free_quote_fails_before_creating_any_jobs(self):
        response = await self.client.post('/batches', headers={'Idempotency-Key': 'mode-quote-00000001'},
            data={'expected_mode': 'real', 'brief': json.dumps({'photos': [{'outputs': [{'model_type': 'Product only'}]}]})},
            files={'images': ('photo.png', self.image, 'image/png')})
        self.assertEqual(response.status_code, 412, response.text)
        self.assertEqual((await self.client.get('/jobs')).json(), [])


    async def test_bulk_normalization_keeps_health_requests_responsive(self):
        import threading
        from app.services import uploads
        entered, release = threading.Event(), threading.Event()
        normalize = uploads.normalize_image_bytes
        def waiting(contents):
            entered.set()
            if not release.wait(3):
                raise RuntimeError('Normalization blocked API responsiveness.')
            return normalize(contents)
        with patch.object(uploads, 'normalize_image_bytes', side_effect=waiting):
            task = asyncio.create_task(self.submit_batch())
            try:
                async with asyncio.timeout(2):
                    while not entered.is_set():
                        await asyncio.sleep(.01)
                    self.assertEqual((await self.client.get('/health')).status_code, 200)
                    self.assertFalse(task.done())
            finally:
                release.set()
            self.assertEqual((await task).status_code, 202)


if __name__ == '__main__':
    unittest.main()
