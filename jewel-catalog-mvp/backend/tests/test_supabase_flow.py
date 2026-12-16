"""Exercise the real HTTP handlers against a simulated Supabase REST service."""
import json
import os
import re
import time
import secrets
from pathlib import Path
from unittest.mock import patch

import httpx
import test_catalog_flow as local_tests


class SupabaseFlowTests(local_tests.CatalogFlowTests):
    async def test_shop_photo_uses_private_cloud_storage(self):
        from app.routers.suite import key
        self.user = self.AuthUser(uid='seller-a', email='a@example.com', email_verified=True, phone='+919999999991')
        sid = key('shop', self.user.uid)
        slug = 'cloud-jewels--' + sid
        self.tables['shops'].append({'id': sid, 'shop_id': sid, 'owner_id': self.user.uid, 'created_at': 1,
            'data': json.dumps({'name': 'Cloud Jewels', 'slug': slug, 'colour': '#516343', 'published': True})})
        self.tables['shop_entitlements'].append({'shop_id': sid, 'expires_at': int(time.time()) + 3600})
        owner_path = f'/suite/owner/shops/{sid}/photo'
        public_path = f'/suite/public/{slug}/photo'
        saved = await self.client.put(owner_path, files={'image': ('shop.png', self.image, 'image/png')})
        self.assertEqual(saved.status_code, 204, saved.text)
        self.assertEqual(len(self.objects), 1)
        public = await self.client.get(public_path)
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.content, next(iter(self.objects.values())))
        self.assertTrue(any(call.url.path.startswith('/storage/v1/object/authenticated/') for call in self.calls))
        self.assertEqual((await self.client.delete(owner_path)).status_code, 204)
        self.assertEqual((await self.client.get(public_path)).status_code, 404)

    async def test_catalog_order_and_removal_use_cloud_records(self):
        from app.routers.suite import key
        sid = key('shop', self.user.uid)
        slug = 'cloud-jewels--' + sid
        self.tables['shops'].append({'id': sid, 'shop_id': sid, 'owner_id': self.user.uid, 'created_at': 1,
            'data': json.dumps({'name': 'Cloud Jewels', 'slug': slug, 'colour': '#516343', 'published': True})})
        self.tables['shop_entitlements'].append({'shop_id': sid, 'expires_at': int(time.time()) + 3600})
        for pid in ('one', 'two'):
            self.tables['products'].append({'id': pid, 'shop_id': sid, 'owner_id': self.user.uid, 'created_at': 1,
                'data': json.dumps({'name': pid, 'category': 'Rings', 'price': None, 'published': True, 'job_id': pid, 'asset': pid})})
        response = await self.client.put('/suite/owner/catalog/order', json={'product_ids': ['two', 'one']})
        self.assertEqual(response.status_code, 200, response.text)
        owner = (await self.client.get('/suite/owner/catalog')).json()
        self.assertEqual([p['id'] for p in owner['products']], ['two', 'one'])
        self.assertEqual(owner['collections'], [])
        self.assertEqual((await self.client.delete('/suite/owner/products/two')).status_code, 204)
        self.assertEqual([p['id'] for p in (await self.client.get('/suite/public/' + slug)).json()['products']], ['one'])
        self.outage = True
        self.assertEqual((await self.client.put('/suite/owner/catalog/order', json={'product_ids': ['one']})).status_code, 503)

    async def test_storefront_details_use_cloud_shop_data_and_fail_closed(self):
        import datetime
        from app.routers.suite import key
        sid = key('shop', self.user.uid)
        slug = 'cloud-jewels--' + sid
        self.tables['shops'].append({'id': sid, 'shop_id': sid, 'owner_id': self.user.uid,
            'created_at': 1, 'data': json.dumps({'name': 'Cloud Jewels', 'slug': slug,
                'colour': '#516343', 'published': True, 'internal_note': 'never public'})})
        self.tables['shop_entitlements'].append({'shop_id': sid, 'expires_at': int(time.time()) + 3600})
        today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).date().isoformat()
        saved = await self.client.put('/suite/owner/storefront', json={
            'description': 'Cloud shop details', 'rate_22k': '8500.25', 'rate_date': today})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.main.app.dependency_overrides.clear()
        public = await self.client.get('/suite/public/' + slug)
        self.assertEqual(public.json()['shop']['details']['description'], 'Cloud shop details')
        self.assertEqual(public.json()['shop']['gold_rates']['rate_22k'], '8500.25')
        self.assertNotIn('internal_note', public.text)
        self.assertNotIn('never public', public.text)
        self.outage = True
        # A warm origin cache cannot bypass the entitlement check during an outage.
        self.assertEqual((await self.client.get('/suite/public/' + slug)).status_code, 503)
        from app.public_cache import catalog_cache
        catalog_cache.clear()
        self.assertEqual((await self.client.get('/suite/public/' + slug)).status_code, 503)

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.tables = {'jobs': [], 'users': [], 'mock_sessions': [], 'shop_entitlements': [],
                       'generation_dispatch': [{'id': 1, 'next_at': 0}]}
        from app.suite_store import TABLES
        self.tables.update({table: [] for table in TABLES})
        self.tables['legacy_owners'] = [{'id':uid,'shop_id':'','owner_id':uid,'data':'{}','created_at':1} for uid in ('seller-a','seller-b','phone-user')]
        self.objects = {}
        self.outage = False
        self.fail_upload = False
        self.public_bucket = False
        self.calls = []
        self.wallets = {}
        original_client = httpx.Client
        self.cloud_patches = [
            patch.dict(os.environ, {'DATA_BACKEND': 'supabase', 'SUPABASE_URL': 'https://catalog.supabase.co', 'SUPABASE_SECRET_KEY': 'sb_secret_test', 'SUPABASE_STORAGE_BUCKET': 'jewel-studio-private'}),
            patch('app.supabase_backend.httpx.Client', side_effect=lambda **kwargs: original_client(transport=httpx.MockTransport(self.handle_request), **kwargs)),
        ]
        for item in self.cloud_patches:
            item.start()
        self.main.init_db()

    async def asyncTearDown(self):
        for item in reversed(self.cloud_patches):
            item.stop()
        await super().asyncTearDown()

    def seed_creations(self, records):
        self.tables['jobs'].extend({
            'job_id': job_id, 'owner_id': owner, 'deleted_at': deleted, 'created_at': created,
            'status': status[0] if status else 'completed', 'filename': 'Jewelry photo', 'image_path': '', 'preferences_json': '{}',
        } for job_id, owner, deleted, created, *status in records)

    def handle_request(self, request):
        self.calls.append(request)
        self.assertEqual(request.headers['apikey'], 'sb_secret_test')
        self.assertNotIn('authorization', request.headers)
        if self.outage:
            return httpx.Response(503, json={'message': 'upstream private diagnostics'})
        path = request.url.path
        if path.startswith('/storage/v1/bucket/'):
            return httpx.Response(200, json={'public': self.public_bucket})
        if path.startswith('/storage/v1/object/'):
            if request.method == 'DELETE':
                bucket = path.rsplit('/', 1)[-1]
                for prefix in json.loads(request.content)['prefixes']:
                    self.objects.pop(bucket + '/' + prefix, None)
                return httpx.Response(200, json=[])
            key = path.removeprefix('/storage/v1/object/').removeprefix('authenticated/')
            if request.method == 'POST':
                if self.fail_upload:
                    return httpx.Response(503)
                self.objects[key] = request.content
                return httpx.Response(200, json={'Key': key})
            if key not in self.objects:
                return httpx.Response(404)
            return httpx.Response(200, content=self.objects[key])
        if '/rpc/' in path:
            return self.handle_rpc(path.rsplit('/', 1)[-1], json.loads(request.content))
        table = path.rsplit('/', 1)[-1]
        rows = self.tables[table]
        params = request.url.params
        def match(row, key, value):
            if key == 'and':
                return row.get('submitted_at', 0) > 0
            if key == 'or' and table == 'jobs':
                cursor = re.fullmatch(r'\(created_at\.lt\.(.+),and\(created_at\.eq\.(.+),job_id\.lt\.(.+)\)\)', value)
                self.assertIsNotNone(cursor)
                created, equal_created, job = map(json.loads, cursor.groups())
                self.assertEqual(created, equal_created)
                return (row['created_at'], row['job_id']) < (created, job)
            actual = row.get(key)
            if value.startswith('not.in.'):
                return actual not in value.removeprefix('not.in.').strip('()').split(',')
            if value.startswith('neq.'):
                return str(actual) != value.removeprefix('neq.')
            if value.startswith('gt.'):
                return actual is not None and actual > int(value[3:])
            if value.startswith('lt.'):
                return actual is not None and actual < int(value[3:])
            rendered = str(actual).lower() if isinstance(actual, bool) else str(actual)
            return rendered == value.removeprefix('eq.')
        matches = [row for row in rows if all(match(row, key, value) for key, value in params.items() if key not in ('select', 'order', 'limit', 'on_conflict', 'offset'))]
        if request.method == 'GET':
            if table == 'jobs':
                matches.sort(key=lambda row: (row['created_at'], row['job_id']), reverse=not params.get('order', '').startswith('created_at.asc'))
            return httpx.Response(200, json=matches[:int(params.get('limit', '10000'))])
        value = json.loads(request.content)
        if request.method == 'PATCH':
            for row in matches:
                row.update(value)
            return httpx.Response(200, json=matches) if 'return=representation' in request.headers.get('prefer', '') else httpx.Response(204)
        key = params.get('on_conflict') or {'jobs': 'job_id', 'users': 'uid', 'mock_sessions': 'session_id'}[table]
        existing = next((row for row in rows if row[key] == value[key]), None)
        if existing:
            if 'ignore-duplicates' in request.headers.get('prefer', ''):
                return httpx.Response(201)
            if 'merge-duplicates' in request.headers.get('prefer', ''):
                existing.update(value)
                return httpx.Response(201)
            return httpx.Response(409)
        defaults = {'users': {'name': '', 'business': ''}, 'mock_sessions': {'image_path': None, 'question_index': 0, 'owner_id': None}, 'jobs': {'attempts': 0, 'lease_until': 0, 'available_at': 0, 'source_ready': True, 'generation_mode': 'mock', 'submitted_at': 0, 'deleted_at': 0, 'purged_at': 0}}.get(table, {})
        rows.append({**defaults, **value})
        return httpx.Response(201)

    async def run_job(self, job_id):
        if not self.worker.MOCK_GENERATION:
            next(row for row in self.tables['jobs'] if row['job_id'] == job_id)['generation_mode'] = 'real'
        self.assertEqual(await self.worker.job_queue.get(), job_id)
        try:
            await self.worker.process_job(job_id)
        finally:
            self.worker.job_queue.task_done()

    def handle_rpc(self, name, args):
        from app.job_policy import PilotLimits, SubmissionError, check_submission
        rows = self.tables['jobs']
        now = int(time.time())
        if name == 'catalog_provider_claim':
            # Shared admission is tested against actual SQL in the 008 checker.
            return self.handle_rpc('catalog_claim', {'p_job_id': args['p_job_id'], 'p_lease_seconds': 120})
        if name == 'catalog_wallet':
            wallet = self.wallets.setdefault(args['p_owner'], {'balance': 10, 'welcome_credits': 10, 'entries': [{'amount': 10, 'kind': 'welcome', 'job_id': None, 'created_at': now}]})
            return httpx.Response(200, json=wallet)
        if name == 'catalog_reserve':
            job = args['p_job']
            existing = next((row for row in rows if job.get('request_key') and row['owner_id'] == job['owner_id'] and row.get('request_key') == job['request_key']), None)
            if existing:
                if existing.get('deleted_at') or existing.get('request_hash') != job.get('request_hash'):
                    return httpx.Response(409, json={'message': 'IDEMPOTENCY_MISMATCH'})
                return httpx.Response(200, json={'job': existing, 'created': False})
            limits = PilotLimits(args['p_daily_user'], args['p_daily_global'], args['p_interval'], args['p_active_user'])
            try:
                check_submission(rows, job['owner_id'], now, limits)
            except SubmissionError as error:
                return httpx.Response(error.status_code, json={'message': error.code})
            saved = {'deleted_at': 0, 'purged_at': 0, 'attempts': 0, 'lease_until': 0, 'available_at': 0, 'source_ready': True, 'generation_mode': 'mock', **job, 'submitted_at': now}
            rows.append(saved)
            return httpx.Response(200, json={'job': saved, 'created': True})
        if name == 'catalog_reserve_batch':
            jobs, owner, batch = args['p_jobs'], args['p_jobs'][0]['owner_id'], args['p_batch_id']
            existing = sorted([row for row in rows if row.get('batch_id') == batch and row['owner_id'] == owner], key=lambda row: row['created_at'])
            if existing:
                if len(existing) != len(jobs) or any(row['deleted_at'] or row['request_hash'] != args['p_hash'] for row in existing):
                    return httpx.Response(409, json={'message': 'IDEMPOTENCY_MISMATCH'})
                return httpx.Response(200, json={'jobs': existing, 'created': False})
            today = now - now % 86400
            if args['p_daily_user'] and sum(row['owner_id'] == owner and row['submitted_at'] >= today for row in rows) + len(jobs) > args['p_daily_user']:
                return httpx.Response(429, json={'message': 'DAILY_LIMIT'})
            if args['p_daily_global'] and sum(row['submitted_at'] >= today for row in rows) + len(jobs) > args['p_daily_global']:
                return httpx.Response(429, json={'message': 'GLOBAL_LIMIT'})
            try:
                check_submission(rows, owner, now, PilotLimits(0, 0, args['p_interval'], args['p_active_user']))
            except SubmissionError as error:
                return httpx.Response(error.status_code, json={'message': error.code})
            saved = [{'deleted_at': 0, 'purged_at': 0, 'attempts': 0, 'lease_until': 0, 'available_at': 0,
                      **job, 'batch_id': batch, 'request_hash': args['p_hash'], 'submitted_at': now} for job in jobs]
            rows.extend(saved)
            return httpx.Response(200, json={'jobs': saved, 'created': True})
        if name == 'catalog_activate_batch':
            for row in rows:
                if row.get('batch_id') == args['p_batch_id'] and row['owner_id'] == args['p_owner'] and row['status'] == 'received':
                    row['source_ready'] = True
            return httpx.Response(200, json=True)
        if name == 'catalog_cancel_batch_upload':
            owned = [row for row in rows if row.get('batch_id') == args['p_batch_id'] and row['owner_id'] == args['p_owner']]
            if not owned or any(row['source_ready'] or row['status'] not in ('received','queued','failed') for row in owned):
                return httpx.Response(200, json={'cancelled': False})
            for row in owned:
                if row['status'] in ('received','queued'):
                    row.update(status='failed', error_code='UPLOAD_CANCELLED')
            return httpx.Response(200, json={'cancelled': True})
        if name == 'catalog_claim':
            for row in rows:
                if row['status'] == 'processing' and row.get('lease_until', 0) < now and row.get('generation_mode') == 'real':
                    row.update(status='failed', error_code='INTERRUPTED_REAL_GENERATION')
                if row['status'] in ('received', 'queued') and not row.get('source_ready', True) and row.get('submitted_at', 0) < now-1800:
                    row.update(status='failed', error_code='UPLOAD_INTERRUPTED')
            for row in rows:
                ready = row['status'] in ('received', 'queued') or (row['status'] == 'processing' and row.get('lease_until', 0) < now and row.get('generation_mode') == 'mock')
                if ready and row.get('source_ready', True) and row.get('available_at', 0) <= now and (not args['p_job_id'] or row['job_id'] == args['p_job_id']):
                    if row.get('attempts', 0) >= 3:
                        row.update(status='failed', error_code='RETRIES_EXHAUSTED')
                        return httpx.Response(200, json=None)
                    row.update(status='processing', attempts=row.get('attempts', 0)+1, lease_token=secrets.token_hex(12), lease_until=now+args['p_lease_seconds'])
                    return httpx.Response(200, json=row)
            return httpx.Response(200, content=b'null')
        row = next((row for row in rows if row['job_id'] == args['p_job_id'] and row.get('lease_token') == args['p_token'] and row['status'] == 'processing'), None)
        if not row:
            return httpx.Response(200, json=False)
        if name == 'catalog_finish':
            row.update(status=args['p_status'], error_code=args['p_error'], lease_token=None, lease_until=0)
        elif name == 'catalog_provider_retry':
            row.update(status='failed' if args['p_exhausted'] else 'queued',
                       error_code='PROVIDER_RATE_LIMIT_EXHAUSTED' if args['p_exhausted'] else 'PROVIDER_RATE_LIMIT',
                       available_at=now+args['p_delay'], lease_token=None, lease_until=0)
        elif name == 'catalog_retry':
            row.update(status='queued', available_at=now+args['p_delay'], lease_token=None, lease_until=0)
        elif name == 'catalog_renew':
            row['lease_until'] = now+args['p_lease_seconds']
        return httpx.Response(200, json=True)

    async def test_health_and_background_presets(self):
        for style, background in [('ivory', 'Soft ivory'), ('sand', 'Warm sand'), ('midnight', 'Midnight')]:
            response = await self.submit({'style': style})
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()['job_id']
            await self.run_job(job_id)
            self.assertEqual(self.worker.get_job_data(job_id)[1]['background'], background)
            prompt = next(value for key, value in self.objects.items() if f'/{job_id}/prompt.txt' in key)
            self.assertIn(background.encode(), prompt)
            self.assertEqual((await self.client.get(f'/jobs/{job_id}')).json()['status'], 'mock_completed')
            self.assertEqual((await self.client.get(f'/jobs/{job_id}/result')).status_code, 409)

    async def test_model_preferences_reach_prompt(self):
        for model in ('Female', 'Male'):
            preferences = {'model_type': model, 'age_range': 'Mature adult', 'skin_tone': 'Deep', 'outfit': 'Formal', 'background': 'Wedding'}
            response = await self.submit({'preferences': json.dumps(preferences)})
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()['job_id']
            await self.run_job(job_id)
            prompt = next(value.decode() for key, value in self.objects.items() if f'/{job_id}/prompt.txt' in key)
            for value in preferences.values():
                self.assertIn(value, prompt)
            self.assertEqual(self.worker.get_job_data(job_id)[1], preferences)

    async def test_source_recovery_and_completed_result(self):
        response = await self.submit()
        job_id = response.json()['job_id']
        self.assertEqual((await self.client.get(f'/jobs/{job_id}/source')).content, self.image)

        def fake_generate(input_path, output_path, preferences):
            self.assertEqual(Path(input_path).read_bytes(), self.image)
            Path(output_path).write_bytes(self.image)
        with patch.object(self.worker, 'MOCK_GENERATION', False), patch.object(self.worker, 'generate_catalog_image', fake_generate):
            await self.run_job(job_id)
        result = await self.client.get(f'/jobs/{job_id}/result')
        self.assertEqual(result.content, self.image)
        self.assertEqual(result.headers['cache-control'], 'private, no-store')
        self.assertEqual((await self.client.get(f'/jobs/{job_id}')).json()['status'], 'completed')
        self.assertEqual(list(self.main.UPLOAD_DIR.iterdir()), [])
        self.objects.clear()
        self.assertEqual((await self.client.get(f'/jobs/{job_id}/source')).status_code, 404)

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
        self.assertEqual((await self.client.get(f'/jobs/{job_id}')).json()['status'], 'mock_completed')
        self.assertEqual((await self.client.get(f'/jobs/{job_id}/source')).content, self.image)

    async def test_legacy_jobs_are_preserved_but_not_assigned_to_a_signin(self):
        self.tables['jobs'].append({'job_id': 'legacy', 'owner_id': None, 'created_at': '', 'status': 'completed', 'deleted_at': 0})
        self.assertEqual((await self.client.get('/jobs')).json(), [])
        for suffix in ('', '/source', '/result'):
            self.assertEqual((await self.client.get('/jobs/legacy' + suffix)).status_code, 404)

    async def test_cloud_failure_never_falls_back_to_sqlite(self):
        self.outage = True
        response = await self.submit()
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(self.tables['jobs'], [])
        self.assertTrue(self.worker.job_queue.empty())
        self.assertEqual(list(self.main.UPLOAD_DIR.iterdir()), [])
        self.assertNotIn('upstream private diagnostics', response.text)
        self.assertEqual((await self.client.get('/me')).status_code, 503)

    async def test_output_upload_failure_cannot_mark_completed(self):
        job_id = (await self.submit()).json()['job_id']
        self.fail_upload = True
        self.tables['jobs'][0]['attempts'] = 2
        await self.run_job(job_id)
        self.assertEqual((await self.client.get(f'/jobs/{job_id}')).json()['status'], 'failed')
        self.assertEqual((await self.client.get(f'/jobs/{job_id}/result')).status_code, 409)

    async def test_public_bucket_and_missing_secret_fail_closed(self):
        from app.supabase_backend import DataStoreError
        self.public_bucket = True
        with self.assertRaises(DataStoreError):
            self.main.init_db()
        with patch.dict(os.environ, {'SUPABASE_SECRET_KEY': ''}):
            self.assertEqual((await self.submit()).status_code, 503)
            self.assertEqual((await self.client.get('/me')).status_code, 503)

    async def test_migration_is_rerunnable_and_preserves_local_data(self):
        from app.migrate_supabase import migrate
        from app.persistence import SQLiteRepository
        local = SQLiteRepository(self.main.DB_PATH)
        local.save_profile('seller-a', 'Alice', 'Jewels', city='Pune', studio_role='shop_owner')
        version = 'a' * 32
        local.swap_profile_avatar('seller-a', version)
        avatar = self.main.GENERATED_DIR / f'avatar-{version}.png'
        avatar.parent.mkdir(exist_ok=True)
        avatar.write_bytes(self.image)
        source = self.main.UPLOAD_DIR / 'migration.png'
        source.write_bytes(self.image)
        local.create_job({'job_id': 'migration-job', 'status': 'processing', 'image_path': str(source), 'owner_id': 'seller-a'})
        migrate(self.main.DB_PATH, apply=False)
        self.assertEqual(self.tables['jobs'], [])
        migrate(self.main.DB_PATH, apply=True)
        self.assertEqual(self.tables['jobs'][0]['status'], 'failed')
        self.assertIs(self.tables['users'][0]['name_confirmed'], True)
        self.assertEqual(self.tables['users'][0]['city'], 'Pune')
        self.assertEqual(self.tables['users'][0]['avatar_version'], version)
        self.assertEqual([data for key, data in self.objects.items() if key.endswith('/avatar.png')], [self.image])
        self.assertTrue(source.exists())
        self.assertEqual(local.get_job('migration-job')['status'], 'processing')
        self.tables['users'][0]['name'] = 'Updated cloud name'
        migrate(self.main.DB_PATH, apply=True)
        self.assertEqual(len(self.tables['jobs']), 1)
        self.assertEqual(self.tables['users'][0]['name'], 'Updated cloud name')

    async def test_migration_retains_anonymous_records_with_missing_files(self):
        from app.migrate_supabase import migrate
        from app.persistence import SQLiteRepository
        local = SQLiteRepository(self.main.DB_PATH)
        local.create_job({'job_id': 'old-anonymous', 'status': 'completed', 'image_path': 'missing-original.png'})
        migrate(self.main.DB_PATH, apply=True)
        job = self.tables['jobs'][0]
        self.assertIsNone(job['owner_id'])
        self.assertEqual(job['job_id'], 'old-anonymous')
        self.assertEqual(self.objects, {})
        self.assertEqual((await self.client.get('/jobs/old-anonymous/source')).status_code, 404)
        self.assertIsNotNone(local.get_job('old-anonymous'))

    async def test_migration_requires_files_for_owned_jobs_before_cloud_writes(self):
        from app.migrate_supabase import migrate
        from app.persistence import SQLiteRepository
        local = SQLiteRepository(self.main.DB_PATH)
        local.create_job({'job_id': 'owned-missing', 'status': 'completed', 'image_path': 'missing.png', 'owner_id': 'seller-a'})
        with self.assertRaises(ValueError):
            migrate(self.main.DB_PATH, apply=True)
        self.assertEqual(self.tables['jobs'], [])
        self.assertEqual(self.objects, {})
