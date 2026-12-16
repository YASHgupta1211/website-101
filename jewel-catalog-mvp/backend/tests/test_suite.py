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
        self.patches = [patch.dict(os.environ, {'DATA_BACKEND':'sqlite','ADMIN_UIDS':'','PUBLIC_WEB_ORIGIN':'http://localhost:5173',
                                               'PILOT_EMAIL_ONLY':'0','PILOT_ALLOWED_UIDS':'','STUDIO_PHONE_VERIFICATION_ENABLED':'0'}),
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
        path = '/suite/owner/shop'
        body = {'name': name, 'published': False, 'lead_consent': True}
        response = await self.client.put(path, json=body)
        self.assertEqual(response.status_code,200,response.text)
        self.set_premium(response.json()['id'], int(datetime.now(timezone.utc).timestamp()) + 3600)
        if published:
            response = await self.client.put(path, json={**body, 'published': True})
            self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def set_premium(self, shop_id, expires_at):
        with closing(sqlite3.connect(self.main.DB_PATH)) as conn, conn:
            conn.execute('INSERT OR REPLACE INTO shop_entitlements VALUES (?,?)', (shop_id, expires_at))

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
        self.assertEqual(wallet['balance'],0)
        self.assertEqual(wallet['entries'], [])
        updated=await self.onboard('New Shop Name')
        self.assertEqual(shop['slug'],updated['slug'])
        self.assertEqual((await self.client.get('/wallet')).json()['balance'],0)

    async def test_shop_photo_can_be_replaced_and_is_public_only_for_a_published_shop(self):
        shop = await self.onboard(published=False)
        owner_path = f"/suite/owner/shops/{shop['id']}/photo"
        public_path = f"/suite/public/{shop['slug']}/photo"
        self.assertEqual((await self.client.get(owner_path)).status_code, 404)

        upload = {'image': ('shop.png', self.png, 'image/png')}
        self.assertEqual((await self.client.put(owner_path, files=upload)).status_code, 204)
        original = await self.client.get(owner_path)
        self.assertEqual(original.headers['cache-control'], 'private, no-store')
        self.assertEqual(original.headers['content-type'], 'image/webp')
        with Image.open(BytesIO(original.content)) as photo:
            self.assertEqual(photo.size, (384, 384))
        self.assertEqual((await self.client.get(public_path)).status_code, 404)

        alice = self.user
        self.user = self.owner('other-shop', '+919999999992')
        await self.onboard(published=False)
        self.assertEqual((await self.client.put(owner_path, files=upload)).status_code, 404)
        self.assertEqual((await self.client.get(owner_path)).status_code, 404)
        self.assertEqual((await self.client.delete(owner_path)).status_code, 404)
        self.user = alice

        self.assertEqual((await self.client.patch('/suite/owner/shop', json={'published': True})).status_code, 200)
        public = await self.client.get(public_path)
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.content, original.content)
        self.assertEqual(public.headers['cache-control'], 'private, no-store')

        invalid = {'image': ('bad.png', b'not an image', 'image/png')}
        self.assertEqual((await self.client.put(owner_path, files=invalid)).status_code, 400)
        self.assertEqual((await self.client.get(public_path)).content, original.content)
        replacement = BytesIO()
        Image.new('RGB', (240, 160), 'purple').save(replacement, 'JPEG')
        self.assertEqual((await self.client.put(owner_path, files={'image': ('new.jpg', replacement.getvalue(), 'image/jpeg')})).status_code, 204)
        self.assertNotEqual((await self.client.get(public_path)).content, original.content)

        self.assertEqual((await self.client.patch('/suite/owner/shop', json={'published': False})).status_code, 200)
        self.assertEqual((await self.client.get(public_path)).status_code, 404)
        self.assertEqual((await self.client.get(owner_path)).status_code, 200)
        self.assertEqual((await self.client.delete(owner_path)).status_code, 204)
        self.assertEqual((await self.client.get(owner_path)).status_code, 404)

    async def test_standalone_studio_and_welcome_claim(self):
        self.user = self.AuthUser(uid='alice', phone='+919999999991')
        self.assertEqual((await self.client.post('/wallet/welcome')).status_code, 403)
        self.user = self.AuthUser(uid='alice', name='Alice', email='studio@example.invalid', email_verified=True,
                                  providers=('google.com',))
        account = (await self.client.get('/suite/account')).json()
        self.assertTrue(account['studio_access'])
        self.assertIsNone(account['shop'])
        initial_profile = (await self.client.get('/me')).json()
        self.assertEqual(initial_profile['completion'], 17)
        self.assertFalse(initial_profile['profile_saved'])
        self.assertTrue(initial_profile['email_verified'])
        self.assertFalse(initial_profile['phone_verification_available'])
        self.assertEqual((await self.client.get('/wallet')).json()['balance'], 0)
        self.assertEqual((await self.client.post('/wallet/welcome')).json(), {'status': 'granted'})
        self.assertEqual((await self.client.post('/wallet/welcome')).json(), {'status': 'already_claimed'})
        self.assertEqual((await self.client.get('/wallet')).json()['balance'], 2)
        profile = {'name': 'Alice Seller', 'city': ' Pune ', 'studio_role': 'shop_owner', 'business': 'Shop'}
        incomplete = (await self.client.put('/me', json={**profile, 'city': ' ', 'age_range': '25_34'})).json()
        self.assertEqual(incomplete['completion'], 67)
        self.assertEqual((await self.client.post('/wallet/onboarding')).json()['awarded'], 0)
        saved = (await self.client.put('/me', json=profile)).json()
        self.assertEqual((saved['completion'], saved['city']), (83, 'Pune'))
        self.assertTrue(saved['profile_saved'])
        self.assertEqual(saved['age_range'], '25_34')
        self.assertEqual((await self.client.post('/wallet/onboarding')).json()['awarded'], 0)
        self.assertEqual((await self.client.get('/wallet')).json()['balance'], 2)
        with patch.dict(os.environ, {'STUDIO_PHONE_VERIFICATION_ENABLED': '1'}):
            self.assertTrue((await self.client.get('/me')).json()['phone_verification_available'])
            self.user = self.AuthUser(uid='alice', email='studio@example.invalid', email_verified=True, phone='+919999999991')
            incomplete = (await self.client.put('/me', json={**profile, 'business': ' '})).json()
            self.assertTrue(incomplete['phone_verified'])
            self.assertEqual(incomplete['completion'], 83)
            self.assertEqual((await self.client.post('/wallet/onboarding')).json()['awarded'], 0)
            self.assertEqual((await self.client.put('/me', json=profile)).json()['completion'], 100)
        self.assertEqual((await self.client.post('/wallet/onboarding')).json(), {
            'awarded': 3, 'profile_credits_remaining': 0,
            'milestones': {'email': 'earned', 'whatsapp': 'unavailable', 'profile': 'earned', 'phone': 'unavailable'},
        })
        self.assertEqual((await self.client.get('/wallet')).json()['balance'], 5)
        edited = await self.client.put('/me', json={
            'name': 'Alice Gupta', 'business': 'Shop', 'email': 'different@example.invalid', 'phone': '+919999999993',
        })
        self.assertEqual(edited.status_code, 200)
        self.assertEqual((edited.json()['name'], edited.json()['city']), ('Alice Gupta', 'Pune'))
        self.assertTrue(edited.json()['profile_saved'])
        self.assertEqual((edited.json()['email'], edited.json()['phone']), ('studio@example.invalid', '+919999999991'))
        self.assertEqual((await self.client.post('/wallet/onboarding')).json()['awarded'], 0)
        self.assertEqual((await self.client.put('/me', json={**profile, 'city': ''})).json()['completion'], 83)
        self.assertEqual((await self.client.post('/wallet/onboarding')).json()['awarded'], 0)
        self.assertEqual((await self.client.get('/wallet')).json()['balance'], 5)
        with patch.object(self.worker, 'MOCK_GENERATION', True), patch.dict(os.environ, {'PILOT_ALLOWED_UIDS': ''}):
            response = await self.client.post('/jobs', files={'image': ('image.png', self.png, 'image/png')})
            self.assertEqual(response.status_code, 202, response.text)
        self.user = self.owner('other', '+919999999992')
        personal = (await self.client.post('/wallet/onboarding')).json()
        self.assertEqual(personal['awarded'], 2)
        self.assertEqual(personal['milestones']['phone'], 'unavailable')
        linked = (await self.client.put('/me', json={**profile, 'studio_role': 'personal', 'business': ''})).json()
        self.assertEqual(linked['completion'], 100)
        self.assertEqual((await self.client.post('/wallet/onboarding')).json()['awarded'], 3)
        self.assertEqual((await self.client.get('/wallet')).json()['balance'], 5)
        self.user = self.AuthUser(uid='repeat-email', email='STUDIO@example.invalid', email_verified=True)
        duplicate = (await self.client.post('/wallet/onboarding')).json()
        self.assertEqual((duplicate['awarded'], duplicate['milestones']['email']), (0, 'already_used'))

    async def test_profile_picture_is_private_and_replacement_preserves_previous_on_error(self):
        path = '/me/avatar'
        original = await self.client.put(path, files={'image': ('picture.png', self.png, 'image/png')})
        self.assertEqual(original.status_code, 200, original.text)
        avatar = await self.client.get(path)
        self.assertEqual(avatar.headers['cache-control'], 'private, no-store')
        with Image.open(BytesIO(avatar.content)) as picture:
            self.assertEqual(picture.size, (384, 384))
        failed = await self.client.put(path, files={'image': ('invalid.png', b'broken', 'image/png')})
        self.assertEqual(failed.status_code, 400)
        self.assertEqual((await self.client.get(path)).content, avatar.content)
        self.user = self.owner('bob', '+919999999992')
        self.assertEqual((await self.client.get(path)).status_code, 404)
        self.user = self.owner('alice', '+919999999991')
        replaced = await self.client.put(path, files={'image': ('picture.png', self.png, 'image/png')})
        self.assertNotEqual(replaced.json()['avatar_version'], original.json()['avatar_version'])
        self.assertEqual(len(list((self.root/'generated').glob('avatar-*.png'))), 1)
        self.assertIsNone((await self.client.delete(path)).json()['avatar_version'])
        self.assertEqual((await self.client.get(path)).status_code, 404)

    async def test_email_pilot_limits_studio_and_one_welcome_grant_to_invited_verified_accounts(self):
        with patch.dict(os.environ, {'PILOT_EMAIL_ONLY': '1', 'PILOT_ALLOWED_UIDS': 'alice,phone-only',
                                     'GENERATION_SUBMISSIONS_ENABLED': '1'}):
            self.user = self.AuthUser(uid='alice', email='alice@example.invalid', email_verified=True, providers=('email',))
            self.assertTrue((await self.client.get('/suite/account')).json()['studio_access'])
            self.assertEqual((await self.client.post('/wallet/welcome')).json(), {'status': 'granted'})
            self.assertEqual((await self.client.post('/wallet/welcome')).json(), {'status': 'already_claimed'})
            self.assertEqual((await self.client.get('/wallet')).json()['balance'], 2)
            with patch.object(self.worker, 'MOCK_GENERATION', True):
                response = await self.client.post('/jobs', files={'image': ('image.png', self.png, 'image/png')})
                self.assertEqual(response.status_code, 202, response.text)
            for user in (self.owner('uninvited', '+919999999992'),
                         self.AuthUser(uid='phone-only', phone='+919999999993')):
                self.user = user
                self.assertFalse((await self.client.get('/suite/account')).json()['studio_access'])
                self.assertEqual((await self.client.post('/wallet/welcome')).status_code, 403)
                self.assertEqual((await self.client.get('/wallet')).status_code, 403)
        self.user = self.owner('alice', '+919999999991')
        self.assertEqual((await self.client.post('/wallet/welcome')).json(), {'status': 'already_claimed'})
        self.assertEqual((await self.client.get('/wallet')).json()['balance'], 2)

    async def test_staff_catalog_hides_existing_shops_and_owner_endpoints(self):
        shop = await self.onboard()
        public = '/suite/public/' + shop['slug']
        self.assertEqual((await self.client.get(public)).status_code, 200)
        with patch.dict(os.environ, {'CATALOG_MODE': 'staff', 'CATALOG_STAFF_UIDS': 'alice'}):
            account = (await self.client.get('/suite/account')).json()
            self.assertTrue(account['catalog_access'])
            self.assertIsNone(account['premium_expires_at'])
            self.assertEqual((await self.client.get('/suite/owner/catalog')).status_code, 200)
            self.assertFalse((await self.client.get('/suite/owner/share-link')).json()['can_share'])
            for suffix in ('', '/photo', '/icon/192.png', '/manifest.webmanifest'):
                self.assertEqual((await self.client.get(public + suffix)).status_code, 404)
            self.user = self.owner('nonstaff', '+919999999993')
            self.assertFalse((await self.client.get('/suite/account')).json()['catalog_access'])
            self.assertEqual((await self.client.get('/suite/owner/catalog')).status_code, 404)
            self.assertEqual((await self.client.put('/suite/owner/shop',
                json={'name': 'New shop', 'lead_consent': True})).status_code, 404)

    async def test_premium_gates_drafts_sharing_warm_cache_and_renewal(self):
        body = {'name': 'Private jeweller', 'lead_consent': True}
        self.assertEqual((await self.client.put('/suite/owner/shop', json={**body, 'published': True})).status_code, 403)
        shop = (await self.client.put('/suite/owner/shop', json=body)).json()
        product = await self.product(published=False)
        fields = {k: product[k] for k in ('job_id', 'name', 'category', 'price')}
        publish = {**fields, 'published': True}
        product_path = '/suite/owner/products/' + product['id']
        public = '/suite/public/' + shop['slug']
        self.assertEqual((await self.client.patch(product_path, json=publish)).status_code, 403)
        self.assertFalse((await self.client.get('/suite/owner/share-link')).json()['can_share'])
        self.assertEqual((await self.client.get(public)).status_code, 404)
        now = int(datetime.now(timezone.utc).timestamp())
        self.set_premium(shop['id'], now + 15)
        self.assertEqual((await self.client.put('/suite/owner/shop', json={**body, 'published': True})).status_code, 200)
        self.assertEqual((await self.client.patch(product_path, json=publish)).status_code, 200)
        image_path = public + '/images/' + product['id']
        for path in (public, image_path):
            response = await self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn('s-maxage=', response.headers['cache-control'])
            self.assertLessEqual(int(response.headers['cache-control'].split('s-maxage=')[1].split(',')[0]), 15)
        self.set_premium(shop['id'], now - 1)
        for path in (public, image_path, public + '/manifest.webmanifest', public + '/icon/192.png', '/suite/customer/' + shop['slug'] + '/me'):
            self.assertEqual((await self.client.get(path)).status_code, 404, path)
        self.assertEqual((await self.client.get('/suite/owner/catalog')).status_code, 200)
        self.set_premium(shop['id'], now + 60)
        self.assertEqual((await self.client.get(image_path)).content, self.png)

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

    async def test_catalog_rejects_outside_images_and_preserves_credits(self):
        await self.onboard()
        item = await self.product()
        before = (await self.client.get('/wallet')).json()
        base = {'job_id': item['job_id'], 'name': 'Outside photo', 'category': 'Rings'}
        for field in ('image_url', 'image', 'image_path', 'asset', 'owner_id'):
            response = await self.client.post('/suite/owner/products', json={**base, field: 'https://outside.invalid/photo.png'})
            self.assertEqual(response.status_code, 422, field)
            response = await self.client.patch('/suite/owner/products/' + item['id'], json={**base, field: 'https://outside.invalid/photo.png'})
            self.assertEqual(response.status_code, 422, field)
        response = await self.client.post('/suite/owner/products', data=base,
            files={'image': ('outside.png', self.png, 'image/png')})
        self.assertEqual(response.status_code, 415)
        self.assertIn('Direct image uploads are not accepted', response.json()['detail'])
        self.assertEqual((await self.client.get('/wallet')).json(), before)
        catalog = (await self.client.get('/suite/owner/catalog')).json()
        self.assertEqual(len(catalog['products']), 1)
        self.assertEqual(catalog['products'][0]['name'], item['name'])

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
                self.assertEqual(response.json(), {'mode': 'mock' if mock else 'real', 'credit_cost': 0 if mock else 1,
                                                   'creative_wishes': True, 'white_background_shot': True})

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
        self.assertIn('public, max-age=', public.headers['cache-control'])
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

    async def test_shop_details_and_gold_rate_edits_save_independently(self):
        shop = await self.onboard()
        account_path = '/suite/account'
        expires_at = (await self.client.get(account_path)).json()['premium_expires_at']
        today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
        rate_payload = {'rate_22k': '6500.50', 'rate_date': today}
        rates = await self.client.patch('/suite/owner/storefront', json=rate_payload)
        self.assertEqual(rates.status_code, 200, rates.text)

        edited = await self.client.patch('/suite/owner/shop', json={
            'name': 'Meera Jewels', 'details': {'contact_phone': '+919999999999', 'address': 'Market Road'},
        })
        self.assertEqual(edited.status_code, 200, edited.text)
        data = edited.json()
        self.assertTrue(data['published'])
        self.assertEqual(data['slug'], shop['slug'])
        self.assertEqual(data['colour'], shop['colour'])
        self.assertEqual(data['gold_rates'], rates.json()['gold_rates'])
        self.assertEqual((await self.client.get(account_path)).json()['premium_expires_at'], expires_at)

        edited_phone = await self.client.patch('/suite/owner/shop', json={'details': {'contact_phone': ''}})
        self.assertEqual(edited_phone.status_code, 200, edited_phone.text)
        self.assertEqual(edited_phone.json()['details'], {'contact_phone': '', 'address': 'Market Road'})
        cleared = await self.client.patch('/suite/owner/storefront', json={})
        self.assertEqual(cleared.status_code, 200, cleared.text)
        self.assertEqual(cleared.json()['details'], edited_phone.json()['details'])
        self.assertIsNone(cleared.json()['gold_rates'])
        self.assertTrue(cleared.json()['published'])

        self.user = self.owner('bob', '+919999999992')
        denied = await self.client.patch('/suite/owner/shop', json={'name': 'Another shop'})
        self.assertEqual(denied.status_code, 403)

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

    async def test_catalog_reorder_persists_for_owner_and_public_but_not_collection_order(self):
        shop = await self.onboard()
        first, second, third = [await self.product(name) for name in ('first', 'second', 'third')]
        collection = (await self.client.put('/suite/owner/collections/wedding', json={
            'name': 'Wedding', 'product_ids': [first['id'], second['id']], 'published': True})).json()
        ids = [third['id'], second['id'], first['id']]
        response = await self.client.put('/suite/owner/catalog/order', json={'product_ids': ids})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'private, no-store')
        owner = (await self.client.get('/suite/owner/catalog')).json()
        self.assertEqual([p['id'] for p in owner['products']], ids)
        self.assertEqual([c['id'] for c in owner['collections']], [collection['id']])
        public = (await self.client.get('/suite/public/' + shop['slug'])).json()
        self.assertEqual([p['id'] for p in public['products']], ids)
        self.assertEqual(len(public['collections']), 1)
        chosen = (await self.client.get('/suite/public/' + shop['slug'] + '?collection=' + collection['id'])).json()
        self.assertEqual([p['id'] for p in chosen['products']], [first['id'], second['id']])
        added = await self.product('added-later')
        self.assertEqual((await self.client.get('/suite/owner/catalog')).json()['products'][-1]['id'], added['id'])

    async def test_catalog_reorder_rejects_foreign_duplicate_and_stale_sets(self):
        await self.onboard()
        item = await self.product()
        path = '/suite/owner/catalog/order'
        self.assertEqual((await self.client.put(path, json={'product_ids': [item['id'], item['id']]})).status_code, 422)
        self.assertEqual((await self.client.put(path, json={'product_ids': []})).status_code, 409)
        self.user = self.owner('bob', '+919999999992')
        await self.onboard('Bob Jewels')
        own = await self.product('bob-job')
        self.assertEqual((await self.client.put(path, json={'product_ids': [item['id'], own['id']]})).status_code, 404)
        self.assertEqual((await self.client.delete('/suite/owner/products/' + item['id'])).status_code, 404)
        self.main.app.dependency_overrides.clear()
        self.assertEqual((await self.client.put(path, json={'product_ids': []})).status_code, 401)

    async def test_catalog_remove_hides_images_and_collection_entries_without_spending_credits(self):
        shop = await self.onboard()
        item = await self.product()
        before = (await self.client.get('/wallet')).json()
        collection = (await self.client.put('/suite/owner/collections/wedding', json={
            'name': 'Wedding', 'product_ids': [item['id']], 'published': True})).json()
        path = '/suite/owner/products/' + item['id']
        self.assertEqual((await self.client.delete(path)).status_code, 204)
        self.assertEqual((await self.client.delete(path)).status_code, 204)
        owner = (await self.client.get('/suite/owner/catalog')).json()
        self.assertEqual(owner['products'], [])
        self.assertEqual(owner['collections'][0]['product_ids'], [])
        self.assertEqual((await self.client.get(path + '/image')).status_code, 404)
        public = '/suite/public/' + shop['slug']
        self.assertEqual((await self.client.get(public)).json()['products'], [])
        self.assertEqual((await self.client.get(public + '?collection=' + collection['id'])).json()['products'], [])
        self.assertEqual((await self.client.get(public + '/images/' + item['id'])).status_code, 404)
        self.assertEqual((await self.client.get('/jobs/' + item['job_id'] + '/result')).content, self.png)
        self.assertEqual((await self.client.get('/wallet')).json(), before)
        # An available completed generation can be deliberately added again.
        restored = await self.product()
        self.assertEqual(restored['id'], item['id'])
        self.assertEqual(len((await self.client.get('/suite/owner/catalog')).json()['products']), 1)

    async def test_public_catalog_cache_hits_revalidates_and_miss_reads_database(self):
        from app.public_cache import catalog_cache
        from app.routers import suite
        shop = await self.onboard()
        product = await self.product()
        path = '/suite/public/' + shop['slug']
        catalog_cache.clear()
        with patch.object(suite, 'catalog_data', wraps=suite.catalog_data) as read:
            first = await self.client.get(path)
            second = await self.client.get(path)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.content, second.content)
            read.assert_called_once()
            cached = await self.client.get(path, headers={'If-None-Match': first.headers['etag']})
            self.assertEqual(cached.status_code, 304)
            self.assertEqual(cached.content, b'')
        for variant in [path + '?collection=missing', '/suite/public/missing-shop']:
            missing = await self.client.get(variant)
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(missing.headers['cache-control'], 'private, no-store')
        image_path = path + '/images/' + product['id']
        image = await self.client.get(image_path)
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image.content, self.png)
        self.assertIn('s-maxage=', image.headers['cache-control'])
        # An owner edit invalidates origin caches; browsers/CDNs may retain their
        # previously fetched public content for the agreed maximum of 30 seconds.
        await self.onboard(published=False)
        self.assertEqual((await self.client.get(path)).status_code, 404)
        self.assertEqual((await self.client.get(path + '/images/' + product['id'])).status_code, 404)
        self.assertEqual((await self.client.get('/suite/owner/preview')).headers['cache-control'], 'private, no-store')
        catalog_cache.clear()
