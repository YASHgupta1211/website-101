"""Concurrency and production configuration checks without cloud/provider calls."""
import asyncio
import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, chdir
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi import Request
from PIL import Image

from app.job_policy import PilotLimits, SubmissionError, validate_deployment
from app.persistence import SQLiteRepository


class LaunchPolicyTests(unittest.TestCase):
    def test_concurrent_reservations_cannot_exceed_global_quota(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = SQLiteRepository(Path(directory) / 'jobs.db')
            repository.initialize()
            limits = PilotLimits(100, 2, 0, 100)
            def reserve(index):
                try:
                    repository.reserve_job({'job_id': str(uuid4()), 'owner_id': f'user-{index}', 'status': 'received', 'image_path': '', 'created_at': '', 'filename': 'test.png'}, limits)
                    return True
                except SubmissionError:
                    return False
            with ThreadPoolExecutor(max_workers=8) as pool:
                self.assertEqual(sum(pool.map(reserve, range(8))), 2)

    def test_production_configuration_rejects_http_and_emulator(self):
        with patch.dict(os.environ, {'APP_ENV': 'production', 'DATA_BACKEND': 'supabase', 'GENERATION_MODE': 'mock', 'ALLOWED_ORIGINS': 'http://localhost:5173', 'FIREBASE_AUTH_EMULATOR_HOST': ''}):
            with self.assertRaises(ValueError):
                validate_deployment()
            os.environ['ALLOWED_ORIGINS'] = 'https://studio.example.com'
            validate_deployment()
            os.environ['FIREBASE_AUTH_EMULATOR_HOST'] = '127.0.0.1:9099'
            with self.assertRaises(ValueError):
                validate_deployment()

    def test_live_production_requires_a_global_limit_and_account_limit_or_invites(self):
        settings = {'APP_ENV': 'production', 'DATA_BACKEND': 'supabase', 'GENERATION_MODE': 'real',
                    'ALLOWED_ORIGINS': 'https://studio.example.com', 'FIREBASE_AUTH_EMULATOR_HOST': '',
                    'OPENAI_API_KEY': 'fixture', 'GENERATION_SUBMISSIONS_ENABLED': '1',
                    'DAILY_USER_LIMIT': '0', 'DAILY_GLOBAL_LIMIT': '50', 'PILOT_ALLOWED_UIDS': ' , '}
        with patch.dict(os.environ, settings):
            with self.assertRaisesRegex(ValueError, 'account daily limit or an invite list'):
                validate_deployment()
            os.environ['PILOT_ALLOWED_UIDS'] = 'pilot-user'
            validate_deployment()
            os.environ['DAILY_GLOBAL_LIMIT'] = '0'
            with self.assertRaisesRegex(ValueError, 'positive global daily limit'):
                validate_deployment()


class PilotBurstTests(unittest.IsolatedAsyncioTestCase):
    async def test_ten_owners_can_upload_while_generation_preparation_is_bounded(self):
        from app.auth import AuthUser, require_user
        from app.services import uploads

        with tempfile.TemporaryDirectory() as directory, ExitStack() as patches:
            root = Path(directory)
            with chdir(directory):
                from app import main, worker

            accounts = {str(i): AuthUser(uid=f'pilot-{i}', email=f'seller{i}@example.invalid',
                        email_verified=True, phone=f'+16505550{i:03}') for i in range(11)}
            settings = {'APP_ENV': 'production', 'DATA_BACKEND': 'sqlite', 'JOB_EXECUTOR': 'inline',
                        'GENERATION_MODE': 'real', 'GENERATION_SUBMISSIONS_ENABLED': '1',
                        'DAILY_USER_LIMIT': '0', 'DAILY_GLOBAL_LIMIT': '50', 'ACTIVE_USER_LIMIT': '1',
                        'GENERATION_UPLOAD_CONCURRENCY': '10', 'IMAGE_PROVIDER_CONCURRENCY': '1',
                        'IMAGE_PROVIDER_INTERVAL_SECONDS': '0',
                        'PILOT_ALLOWED_UIDS': ','.join(accounts[str(i)].uid for i in range(10))}
            patches.enter_context(patch.dict(os.environ, settings))
            for module in (main, worker):
                patches.enter_context(patch.object(module, 'DB_PATH', root / 'jobs.db'))
                patches.enter_context(patch.object(module, 'GENERATED_DIR', root / 'generated'))
            patches.enter_context(patch.object(main, 'UPLOAD_DIR', root / 'uploads'))
            patches.enter_context(patch.object(main, 'job_queue', asyncio.Queue()))
            patches.enter_context(patch.object(worker, 'job_queue', main.job_queue))
            patches.enter_context(patch.object(worker, 'MOCK_GENERATION', False))
            patches.enter_context(patch.object(worker, 'source_check', return_value={'decision': 'clear', 'features': 'A ring'}))
            provider = patches.enter_context(patch.object(worker, 'generate_catalog_image',
                side_effect=lambda source, output, preferences: output.write_bytes(source.read_bytes())))
            main.init_db()

            admission = asyncio.Event()
            admitted = set()

            async def test_identity(request: Request):
                key = request.headers['X-Test-Owner']
                if request.method == 'POST' and request.url.path in ('/jobs', '/batches'):
                    admitted.add(key)
                    if len(admitted) == 10:
                        admission.set()
                return accounts[key]

            patches.enter_context(patch.dict(main.app.dependency_overrides, {require_user: test_identity}))
            image = BytesIO()
            Image.new('RGB', (24, 24), 'white').save(image, 'PNG')
            photo = ('ring.png', image.getvalue(), 'image/png')
            brief = json.dumps({'photos': [{'outputs': [{'model_type': 'Product only', 'shot_style': 'Studio',
                                                        'jewellery_type': 'Ring', 'export_preset': 'Catalogue'}]}]})
            release = threading.Event()
            preparation_started = asyncio.Event()
            loop = asyncio.get_running_loop()
            normalize = uploads.normalize_image_bytes

            def hold_preparation(contents):
                loop.call_soon_threadsafe(preparation_started.set)
                if not release.wait(5):
                    raise RuntimeError('Test failed to admit ten concurrent uploads')
                return normalize(contents)

            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='http://test') as client:
                async def submit(index, *, single=False):
                    headers = {'X-Test-Owner': str(index), 'Idempotency-Key': f'pilot-request-{index:04}'}
                    if single:
                        return await client.post('/jobs', headers=headers, files={'image': photo})
                    return await client.post('/batches', headers=headers, data={'expected_mode': 'real', 'brief': brief}, files={'images': photo})

                for index in range(10):
                    headers = {'X-Test-Owner': str(index)}
                    response = await client.post('/wallet/welcome', headers=headers)
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual((await client.get('/wallet', headers=headers)).json()['balance'], 2)

                with patch.object(uploads, 'normalize_image_bytes', side_effect=hold_preparation) as prepared:
                    burst = asyncio.gather(*(submit(i) for i in range(10)))
                    try:
                        await asyncio.wait_for(admission.wait(), timeout=4)
                        await asyncio.wait_for(preparation_started.wait(), timeout=1)
                        self.assertEqual(prepared.call_count, 1)
                        self.assertEqual((await client.get('/health')).status_code, 200)
                        overflow = await submit(10, single=True)
                        self.assertEqual((overflow.status_code, overflow.headers.get('Retry-After')), (429, '10'))
                    finally:
                        release.set()
                        responses = await burst

                job_ids = []
                for response in responses:
                    self.assertEqual(response.status_code, 202, response.text)
                    job_ids.append(response.json()['jobs'][0]['job_id'])
                self.assertEqual(len(set(job_ids)), 10)
                self.assertEqual((await submit(10)).status_code, 403)
                self.assertEqual((await submit(0)).json()['jobs'][0]['job_id'], job_ids[0])
                provider.assert_not_called()

                for _ in job_ids:
                    self.assertTrue(await worker.process_job())
                self.assertEqual(provider.call_count, 10)
                for index, job_id in enumerate(job_ids):
                    headers = {'X-Test-Owner': str(index)}
                    foreign = {'X-Test-Owner': str((index + 1) % 10)}
                    result = f'/jobs/{job_id}/result'
                    self.assertEqual((await client.get(result, headers=headers)).status_code, 200)
                    self.assertEqual((await client.get(result, headers=foreign)).status_code, 404)
                    credits = (await client.get('/wallet', headers=headers)).json()
                    self.assertEqual(credits['balance'], 1)
                    self.assertEqual(sum(entry['kind'] == 'image' for entry in credits['entries']), 1)
                self.assertEqual((await client.post('/wallet/welcome', headers={'X-Test-Owner': '0'})).status_code, 200)
                self.assertEqual((await client.get('/wallet', headers={'X-Test-Owner': '0'})).json()['balance'], 1)
