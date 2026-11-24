"""Business-suite API tests: temporary data, signed identity doubles, no messages."""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
import httpx
from PIL import Image


class BusinessSuiteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app import main, worker
        from app.auth import AuthUser, require_user
        self.main, self.worker, self.AuthUser = main, worker, AuthUser
        self.require_user = require_user
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.patches = [patch.dict(os.environ, {'DATA_BACKEND':'sqlite','ADMIN_UIDS':'','PUBLIC_WEB_ORIGIN':'http://localhost:5173'}),
                        patch.object(main,'DB_PATH',self.root/'jobs.db'),patch.object(main,'UPLOAD_DIR',self.root/'uploads'),
                        patch.object(main,'GENERATED_DIR',self.root/'generated'),patch.object(worker,'GENERATED_DIR',self.root/'generated')]
        for item in self.patches: item.start()
        main.init_db()
        self.user = self.owner('alice','+919999999991')
        main.app.dependency_overrides[require_user] = lambda: self.user
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),base_url='http://test')
        image = BytesIO(); Image.new('RGB',(24,24),'gold').save(image,format='PNG'); self.png=image.getvalue()

    async def asyncTearDown(self):
        await self.client.aclose()
        self.main.app.dependency_overrides.clear()
        for item in reversed(self.patches): item.stop()
        self.directory.cleanup()

    def owner(self,uid,phone):
        return self.AuthUser(uid=uid,phone=phone,email=uid+'@example.invalid',email_verified=True,providers=('google.com','phone'))

    async def onboard(self,name='Alice Jewels',published=True):
        response=await self.client.put('/suite/owner/shop',json={'name':name,'published':published,'lead_consent':True})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    async def product(self,job='job-1',published=True):
        from app.persistence import get_repository
        from app.supabase_backend import get_files
        repo=get_repository(self.main.DB_PATH)
        if not repo.get_job(job):
            repo.create_job({'job_id':job,'owner_id':self.user.uid,'status':'completed','image_path':''})
            get_files(generated=self.main.GENERATED_DIR).save_output(self.user.uid,job,self.png)
        response=await self.client.post('/suite/owner/products',json={'job_id':job,'name':'Gold necklace','category':'Necklaces','published':published,'price':'999.50'})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    async def test_new_customer_cannot_get_wallet_or_generation_bonus(self):
        self.user=self.AuthUser(uid='customer',phone='+919999999993')
        self.assertEqual((await self.client.get('/wallet')).status_code,403)
        self.assertFalse((await self.client.get('/suite/account')).json()['studio_access'])
        response=await self.client.post('/jobs',files={'image':('image.png',self.png,'image/png')})
        self.assertEqual(response.status_code,403)
        self.assertEqual((await self.client.put('/suite/owner/shop',json={'name':'Customer Shop','lead_consent':True})).status_code,403)
        self.user=self.owner('google-no-phone','')
        self.assertEqual((await self.client.put('/suite/owner/shop',json={'name':'New Shop','lead_consent':True})).status_code,403)

    async def test_onboarding_is_verified_consentful_and_idempotent(self):
        body={'name':'Alice Jewels','lead_consent':False}
        self.assertEqual((await self.client.put('/suite/owner/shop',json=body)).status_code,422)
        body.update(lead_consent=True,phone='+919999999994')
        self.assertEqual((await self.client.put('/suite/owner/shop',json=body)).status_code,422)
        shop=await self.onboard()
        wallet=(await self.client.get('/wallet')).json()
        self.assertEqual(wallet['balance'],10)
        self.assertEqual(len(wallet['entries']),1)
        updated=await self.onboard('New Shop Name')
        self.assertEqual(shop['slug'],updated['slug'])
        self.assertEqual((await self.client.get('/wallet')).json()['balance'],10)
        self.user=self.owner('other', '+919999999991')
        self.assertEqual((await self.client.put('/suite/owner/shop',json={'name':'Other Shop','lead_consent':True})).status_code,409)
        self.assertIsNone((await self.client.get('/suite/account')).json()['shop'])

    async def test_existing_credit_balance_is_preserved(self):
        with closing(sqlite3.connect(self.main.DB_PATH)) as conn, conn:
            conn.execute("INSERT INTO wallets VALUES ('alice',7)")
            conn.execute("INSERT INTO wallet_entries(entry_id,owner_id,amount,kind) VALUES ('welcome:alice','alice',10,'welcome')")
            conn.execute("INSERT INTO legacy_owners VALUES ('alice','','alice','{}',1)")
        self.assertEqual((await self.client.get('/wallet')).json()['balance'],7)
        await self.onboard()
        self.assertEqual((await self.client.get('/wallet')).json()['balance'],7)

    async def test_private_publication_and_snapshot_survive_history_deletion(self):
        shop=await self.onboard(published=False)
        item=await self.product(published=False)
        url='/suite/public/'+shop['slug']
        self.assertEqual((await self.client.get(url)).status_code,404)
        await self.onboard(published=True)
        self.assertEqual((await self.client.get(url)).json()['products'],[])
        self.assertEqual((await self.client.get(url+'/images/'+item['id'])).status_code,404)
        body={k:item[k] for k in ('job_id','name','category','price','published')};body['published']=True
        self.assertEqual((await self.client.patch('/suite/owner/products/'+item['id'],json=body)).status_code,200)
        self.assertEqual((await self.client.get(url+'/images/'+item['id'])).content,self.png)
        payload=(await self.client.get(url)).json()
        self.assertNotIn('job_id',payload['products'][0])
        self.assertNotIn('phone',json.dumps(payload))
        self.assertEqual((await self.client.delete('/jobs/job-1')).status_code,204)
        from app.supabase_backend import get_files
        files=get_files(generated=self.main.GENERATED_DIR)
        files.delete(files.location(self.user.uid,'job-1','result.png'))
        self.assertEqual((await self.client.get(url+'/images/'+item['id'])).content,self.png)
        self.assertEqual((await self.client.patch('/suite/owner/products/'+item['id'],json=body)).status_code,200)
        await self.onboard(published=False)
        self.assertEqual((await self.client.get(url+'/images/'+item['id'])).status_code,404)

    async def test_only_own_completed_images_can_be_published(self):
        await self.onboard()
        await self.product()
        self.user=self.owner('bob','+919999999992')
        await self.onboard('Bob Jewels')
        response=await self.client.post('/suite/owner/products',json={'job_id':'job-1','name':'Stolen','category':'Rings'})
        self.assertEqual(response.status_code,422)
        from app.persistence import get_repository
        get_repository(self.main.DB_PATH).create_job({'job_id':'mock','owner_id':'bob','status':'mock_completed','image_path':''})
        response=await self.client.post('/suite/owner/products',json={'job_id':'mock','name':'Mock','category':'Rings'})
        self.assertEqual(response.status_code,422)

    async def test_completed_image_can_be_categorised_without_more_credits(self):
        shop = await self.onboard()
        item = await self.product()
        balance = (await self.client.get('/wallet')).json()['balance']
        response = await self.client.post('/suite/owner/products', json={
            'job_id': item['job_id'], 'name': 'Wedding necklace', 'category': 'Wedding picks', 'published': True,
        })
        self.assertEqual(response.status_code, 200, response.text)
        catalog = (await self.client.get('/suite/owner/catalog')).json()
        self.assertEqual(len(catalog['products']), 1)
        self.assertEqual(catalog['products'][0]['category'], 'Wedding picks')
        self.assertEqual((await self.client.get('/wallet')).json()['balance'], balance)
        public = (await self.client.get('/suite/public/' + shop['slug'])).json()
        self.assertEqual(public['products'][0]['name'], 'Wedding necklace')

    async def test_public_generation_settings_match_worker_mode(self):
        for mock in (True, False):
            with patch.object(self.worker, 'MOCK_GENERATION', mock):
                response = await self.client.get('/generation-settings')
                self.assertEqual(response.json(), {'mode': 'mock' if mock else 'real', 'credit_cost': 0 if mock else 1})

    async def test_collections_and_owner_isolation(self):
        shop=await self.onboard()
        item=await self.product()
        draft=await self.product('draft',False)
        collection=(await self.client.put('/suite/owner/collections/wedding',json={'name':'Wedding picks','product_ids':[item['id'],draft['id']],'published':True})).json()
        result=(await self.client.get('/suite/public/'+shop['slug']+'?collection='+collection['id'])).json()
        self.assertEqual([p['id'] for p in result['products']],[item['id']])
        self.user=self.owner('bob','+919999999992');await self.onboard('Bob')
        self.assertEqual((await self.client.get('/suite/owner/products/'+item['id']+'/image')).status_code,404)
        self.assertEqual((await self.client.put('/suite/owner/collections/stolen',json={'name':'Bad','product_ids':[item['id']]})).status_code,404)

    async def test_customer_signup_favourites_callbacks_and_no_extra_credits(self):
        shop=await self.onboard();item=await self.product()
        self.user=self.AuthUser(uid='customer',phone='+919999999993')
        prefix='/suite/customer/'+shop['slug']
        self.assertEqual((await self.client.put(prefix+'/favourites/'+item['id'])).status_code,403)
        self.assertEqual((await self.client.put(prefix+'/profile',json={'name':'Customer','consent':False})).status_code,422)
        response=await self.client.put(prefix+'/profile',json={'name':'Customer','consent':True})
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.json()['marketing'])
        for _ in range(2):self.assertEqual((await self.client.put(prefix+'/favourites/'+item['id'])).status_code,200)
        self.assertEqual((await self.client.get(prefix+'/me')).json()['favourites'],[item['id']])
        callback=prefix+'/callbacks/'+item['id']
        body={'request_key':'callback-idempotent-123'}
        for _ in range(2):self.assertEqual((await self.client.post(callback,json=body)).status_code,200)
        self.assertEqual(len((await self.client.get(prefix+'/me')).json()['callbacks']),1)
        self.assertEqual((await self.client.get('/wallet')).status_code,403)
        for i in range(4):self.assertEqual((await self.client.post(callback,json={'request_key':f'callback-more-{i:03d}'})).status_code,200)
        self.assertEqual((await self.client.post(callback,json={'request_key':'callback-sixth-123'})).status_code,429)
        self.user=self.owner('alice','+919999999991')
        leads=(await self.client.get('/suite/owner/customers')).json()
        self.assertEqual(leads['customers'][0]['phone'],'+919999999993')
        cid=leads['callbacks'][0]['id']
        self.assertEqual((await self.client.patch('/suite/owner/callbacks/'+cid,json={'status':'Contacted'})).status_code,200)
        self.user=self.owner('bob','+919999999992');await self.onboard('Bob')
        self.assertEqual((await self.client.get('/suite/owner/customers')).json()['customers'],[])
        self.assertEqual((await self.client.patch('/suite/owner/callbacks/'+cid,json={'status':'Closed'})).status_code,404)

    async def test_platform_admin_is_explicitly_allowlisted(self):
        await self.onboard()
        self.assertEqual((await self.client.get('/suite/admin/leads')).status_code,403)
        with patch.dict(os.environ,{'ADMIN_UIDS':'alice'}):
            response=await self.client.get('/suite/admin/leads')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['owners'][0]['phone'],self.user.phone)

    async def test_manifest_icons_and_qr_are_shop_scoped(self):
        shop=await self.onboard()
        prefix='/suite/public/'+shop['slug']
        manifest=await self.client.get(prefix+'/manifest.webmanifest')
        self.assertIn('application/manifest+json',manifest.headers['content-type'])
        self.assertEqual(manifest.json()['scope'],'http://localhost:5173/shop/'+shop['slug']+'/')
        self.assertEqual(manifest.json()['id'],manifest.json()['start_url'])
        image=Image.open(BytesIO((await self.client.get(prefix+'/icon/192.png')).content))
        self.assertEqual(image.size,(192,192))
        self.assertEqual((await self.client.get(prefix+'/icon/10.png')).status_code,404)
        self.assertEqual((await self.client.get('/suite/owner/qr')).status_code,503)
        with patch.dict(os.environ,{'PUBLIC_WEB_ORIGIN':'https://jewels.example.com','PUBLIC_API_ORIGIN':'https://api.example.com','FIREBASE_AUTH_EMULATOR_HOST':''}):
            qr=await self.client.get('/suite/owner/qr')
        self.assertEqual(qr.status_code,200);self.assertEqual(Image.open(BytesIO(qr.content)).format,'PNG')
        self.main.app.dependency_overrides.clear()
        self.assertEqual((await self.client.get('/suite/owner/catalog')).status_code,401)
        self.assertEqual((await self.client.get(prefix)).status_code,200)

    async def test_share_link_requires_public_web_api_and_real_auth(self):
        shop = await self.onboard()
        public = {'PUBLIC_WEB_ORIGIN': 'https://jewels.example.com', 'PUBLIC_API_ORIGIN': 'https://api.example.com', 'FIREBASE_AUTH_EMULATOR_HOST': ''}
        with patch.dict(os.environ, public):
            details = (await self.client.get('/suite/owner/share-link')).json()
            self.assertEqual(details['url'], 'https://jewels.example.com/shop/' + shop['slug'] + '/')
            self.assertTrue(details['can_share'])
            for settings in (
                {'PUBLIC_WEB_ORIGIN': 'https://localhost:5174'},
                {'PUBLIC_WEB_ORIGIN': 'http://192.168.1.20:5174'},
                {'PUBLIC_WEB_ORIGIN': 'https://127.0.0.1'},
                {'PUBLIC_API_ORIGIN': 'http://127.0.0.1:8001'},
                {'FIREBASE_AUTH_EMULATOR_HOST': '127.0.0.1:9099'},
            ):
                with patch.dict(os.environ, settings):
                    self.assertFalse((await self.client.get('/suite/owner/share-link')).json()['can_share'])
                    self.assertEqual((await self.client.get('/suite/owner/qr')).status_code, 503)

    async def test_share_link_respects_shop_collection_publication_and_ownership(self):
        await self.onboard(published=False)
        public = {'PUBLIC_WEB_ORIGIN': 'https://jewels.example.com', 'PUBLIC_API_ORIGIN': 'https://api.example.com', 'FIREBASE_AUTH_EMULATOR_HOST': ''}
        with patch.dict(os.environ, public):
            self.assertFalse((await self.client.get('/suite/owner/share-link')).json()['can_share'])
            await self.onboard(published=True)
            collection = (await self.client.put('/suite/owner/collections/wedding', json={'name': 'Wedding', 'product_ids': [], 'published': False})).json()
            path = '/suite/owner/share-link?collection=' + collection['id']
            self.assertFalse((await self.client.get(path)).json()['can_share'])
            await self.client.put('/suite/owner/collections/wedding', json={'name': 'Wedding', 'product_ids': [], 'published': True})
            details = (await self.client.get(path)).json()
            self.assertTrue(details['can_share'])
            self.assertTrue(details['url'].endswith('/collections/' + collection['id']))
            self.user = self.owner('bob', '+919999999992')
            await self.onboard('Bob')
            self.assertEqual((await self.client.get(path)).status_code, 404)

    async def test_cached_icon_rechecks_publication_and_changes_with_branding(self):
        from app.routers import suite
        from app.public_cache import icon_cache
        icon_cache.clear()
        shop = await self.onboard()
        path = '/suite/public/' + shop['slug'] + '/icon/192.png'
        with patch.object(suite.Image, 'new', wraps=suite.Image.new) as render:
            first = await self.client.get(path)
            self.assertEqual(first.status_code, 200)
            calls = render.call_count
            second = await self.client.get(path)
            self.assertEqual(second.content, first.content)
            self.assertEqual(render.call_count, calls)
            self.assertEqual(second.headers['cache-control'], 'private, no-store')
            await self.onboard('Different Brand')
            changed = await self.client.get(path)
            self.assertEqual(changed.status_code, 200)
            self.assertNotEqual(changed.content, first.content)
            self.assertGreater(render.call_count, calls)
            await self.onboard(published=False)
            self.assertEqual((await self.client.get(path)).status_code, 404)
        icon_cache.clear()

    async def test_customer_page_details_and_rates_are_public_without_owner_contacts(self):
        shop = await self.onboard()
        today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
        body = {'description': 'Handmade jewellery in Jaipur', 'address': '12 Test Market, Jaipur',
                'opening_hours': 'Mon–Sat, 10 am–8 pm', 'contact_phone': '+911234567890',
                'rate_22k': '8500.50', 'rate_24k': '9273.25', 'rate_date': today}
        saved = await self.client.put('/suite/owner/storefront', json=body)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.headers['cache-control'], 'private, no-store')
        first_updated = saved.json()['gold_rates']['updated_at']
        # Saving an unrelated detail must not make an unchanged rate appear newly updated.
        with patch('app.routers.suite.time.time', return_value=first_updated + 120):
            saved = await self.client.put('/suite/owner/storefront', json={**body, 'description': 'New description'})
        self.assertEqual(saved.json()['gold_rates']['updated_at'], first_updated)
        await self.onboard('Renamed Jewels')
        self.main.app.dependency_overrides.clear()
        public = await self.client.get('/suite/public/' + shop['slug'])
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.headers['cache-control'], 'private, no-store')
        data = public.json()['shop']
        self.assertEqual(data['name'], 'Renamed Jewels')
        self.assertEqual(data['details']['description'], 'New description')
        self.assertEqual(data['details']['contact_phone'], body['contact_phone'])
        self.assertEqual(data['gold_rates']['date'], today)
        self.assertEqual(data['gold_rates']['rate_22k'], '8500.50')
        self.assertNotIn('owner_id', data)
        self.assertNotIn(self.user.phone, public.text)
        self.assertNotIn(self.user.email, public.text)

    async def test_gold_rate_validation_clear_and_unpublished_shop(self):
        shop = await self.onboard()
        today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
        path = '/suite/owner/storefront'
        for body in [
            {'rate_22k': '8500'}, {'rate_date': today.isoformat()},
            {'rate_22k': '8500', 'rate_date': (today + timedelta(days=1)).isoformat()},
            {'rate_22k': '-1', 'rate_date': today.isoformat()},
            {'rate_22k': '0', 'rate_date': today.isoformat()},
            {'rate_22k': '1.001', 'rate_date': today.isoformat()},
            {'rate_22k': 'NaN', 'rate_date': today.isoformat()},
            {'rate_22k': '100000000', 'rate_date': today.isoformat()},
            {'description': 'x' * 501}, {'contact_phone': 'javascript:alert(1)'},
            {'owner_id': 'someone-else'},
        ]:
            self.assertEqual((await self.client.put(path, json=body)).status_code, 422, body)
        old_date = (today - timedelta(days=1)).isoformat()
        saved = await self.client.put(path, json={'rate_24k': '9000', 'rate_date': old_date})
        self.assertEqual(saved.status_code, 200)
        self.assertIsNone(saved.json()['gold_rates']['rate_22k'])
        self.assertEqual(saved.json()['gold_rates']['date'], old_date)
        cleared = await self.client.put(path, json={'description': 'Rates on request'})
        self.assertIsNone(cleared.json()['gold_rates'])
        await self.onboard(published=False)
        self.assertEqual((await self.client.get('/suite/public/' + shop['slug'])).status_code, 404)

    async def test_customer_page_settings_are_owner_scoped(self):
        shop = await self.onboard()
        path = '/suite/owner/storefront'
        await self.client.put(path, json={'description': 'Alice only'})
        self.user = self.owner('bob', '+919999999992')
        self.assertEqual((await self.client.put(path, json={'description': 'No shop'})).status_code, 403)
        await self.onboard('Bob Jewels')
        await self.client.put(path, json={'description': 'Bob only'})
        self.assertEqual((await self.client.get('/suite/public/' + shop['slug'])).json()['shop']['details']['description'], 'Alice only')
        self.main.app.dependency_overrides.clear()
        self.assertEqual((await self.client.put(path, json={})).status_code, 401)

    async def test_customer_categories_include_only_published_products(self):
        shop = await self.onboard()
        ring = await self.product('ring')
        await self.client.patch('/suite/owner/products/' + ring['id'], json={
            'job_id': 'ring', 'name': 'Floral ring', 'category': 'Rings & bands', 'published': True})
        await self.product('necklace')
        hidden = await self.product('hidden', published=False)
        await self.client.patch('/suite/owner/products/' + hidden['id'], json={
            'job_id': 'hidden', 'name': 'Private design', 'category': 'Secret category', 'published': False})
        public = await self.client.get('/suite/public/' + shop['slug'])
        self.assertEqual({p['category'] for p in public.json()['products']}, {'Rings & bands', 'Necklaces'})
        self.assertNotIn('Secret category', public.text)
        self.assertNotIn('Private design', public.text)
