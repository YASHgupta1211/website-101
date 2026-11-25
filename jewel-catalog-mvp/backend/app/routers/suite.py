"""Owner-managed catalogs, public storefronts and private customer actions."""
import hashlib
import ipaddress
import json
import os
import re
import time
from decimal import Decimal
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from urllib.parse import urlparse

import qrcode
from PIL import Image, ImageDraw, ImageFont
from fastapi import APIRouter, Depends, HTTPException, Response, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.auth import AuthUser, require_user, require_verified_user
from app.persistence import get_repository
from app.suite_store import SuiteStore
from app.supabase_backend import get_files
from app.public_cache import icon_cache, public_cached_bytes, catalog_cache_key, public_catalog_response

router = APIRouter(prefix='/suite', tags=['Shop catalogs'])


def store():
    from app.main import DB_PATH
    return SuiteStore(DB_PATH)


def record(table, sid, uid, key, data):
    return {'id': key, 'shop_id': sid, 'owner_id': uid, 'data': data, 'created_at': int(time.time())}


def key(*parts):
    return hashlib.sha256(':'.join(parts).encode()).hexdigest()[:32]


def flat(row):
    return {'id': row['id'], **row['data']}


def catalog_products(shop):
    products = [row for row in store().rows('products', shop_id=shop['id']) if not row['data'].get('removed')]
    layout = store().rows('collections', shop_id=shop['id'], id=key('catalog-order', shop['id']))
    positions = {pid: index for index, pid in enumerate(layout[0]['data']['product_ids'])} if layout else {}
    return sorted(products, key=lambda row: positions.get(row['id'], len(positions)))


def own_shop(user):
    rows = store().rows('shops', owner_id=user.uid)
    if not rows:
        raise HTTPException(403, 'Set up your shop and verify your phone first.')
    return rows[0]


def require_studio_owner(user: AuthUser = Depends(require_verified_user)):
    if not store().rows('shops', owner_id=user.uid) and not store().rows('legacy_owners', id=user.uid):
        raise HTTPException(403, 'Set up your shop with Google and a verified phone to use the studio.')
    return user


def public_shop(slug):
    rows = store().rows('shops', id=slug.rsplit('--', 1)[-1])
    if not rows or rows[0]['data']['slug'] != slug or not rows[0]['data']['published']:
        raise HTTPException(404, 'This shop is not published.')
    return rows[0]


def owned_record(table, shop, item_id):
    rows = store().rows(table, id=item_id, shop_id=shop['id'])
    if not rows:
        raise HTTPException(404, 'Item not found.')
    return rows[0]


def public_product(shop, pid):
    item = owned_record('products', shop, pid)
    if not item['data']['published'] or item['data'].get('removed'):
        raise HTTPException(404, 'Item not found.')
    return item


def web_origin():
    origin = os.getenv('PUBLIC_WEB_ORIGIN', 'http://localhost:5173' if os.getenv('APP_ENV') != 'production' else '').rstrip('/')
    parsed = urlparse(origin)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.path or parsed.query or parsed.fragment or parsed.username or (os.getenv('APP_ENV') == 'production' and parsed.scheme != 'https'):
        raise HTTPException(503, 'The public shop address is not configured.')
    return origin


def public_https_origin(origin):
    parsed = urlparse(origin)
    host = (parsed.hostname or '').lower().rstrip('.')
    if parsed.scheme != 'https' or not host or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
        return False
    if '.' not in host or host == 'localhost' or host.endswith(('.localhost', '.local', '.test', '.invalid')):
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return True


def shop_share_details(shop, collection=None):
    path = ''
    published = shop['data']['published']
    if collection:
        item = owned_record('collections', shop, collection)
        path = 'collections/' + item['id']
        published = published and item['data']['published']
    origin = web_origin()
    url = origin + '/shop/' + shop['data']['slug'] + '/' + path
    hosted = public_https_origin(origin) and public_https_origin(os.getenv('PUBLIC_API_ORIGIN', 'http://127.0.0.1:8000')) and not os.getenv('FIREBASE_AUTH_EMULATOR_HOST')
    reason = '' if hosted and published else (
        'This is a preview on this computer. Customer links and QR codes will work after the website is hosted online.'
        if not hosted else 'Publish this shop and collection before sharing with customers.'
    )
    return {'url': url, 'can_share': bool(hosted and published), 'reason': reason}


class Body(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class ShopBody(Body):
    name: str = Field(min_length=2, max_length=80)
    colour: str = Field(default='#516343', pattern='^#[0-9a-fA-F]{6}$')
    published: bool = False
    lead_consent: bool


class StorefrontBody(Body):
    description: str = Field(default='', max_length=500)
    address: str = Field(default='', max_length=300)
    opening_hours: str = Field(default='', max_length=160)
    contact_phone: str = Field(default='', pattern=r'^(\+[1-9]\d{7,14})?$')
    rate_22k: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    rate_24k: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    rate_date: date | None = None

    @model_validator(mode='after')
    def dated_rates(self):
        has_rates = self.rate_22k is not None or self.rate_24k is not None
        if has_rates != (self.rate_date is not None):
            raise ValueError('Set a date with your gold rates, or clear both rates and the date.')
        today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
        if self.rate_date and self.rate_date > today:
            raise ValueError('Gold rates cannot have a future date.')
        return self


class ProductBody(Body):
    job_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=40)
    price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    published: bool = False


class CollectionBody(Body):
    name: str = Field(min_length=1, max_length=80)
    product_ids: list[str] = Field(max_length=500)
    published: bool = False


class CatalogOrderBody(Body):
    product_ids: list[str] = Field(max_length=5000)


class CustomerBody(Body):
    name: str = Field(min_length=1, max_length=80)
    consent: bool
    marketing: bool = False


class CallbackBody(Body):
    request_key: str = Field(min_length=16, max_length=128, pattern='^[A-Za-z0-9_-]+$')


class StatusBody(Body):
    status: str = Field(pattern='^(New|Contacted|Closed)$')


@router.get('/account')
def account(user: AuthUser = Depends(require_user)):
    shops = store().rows('shops', owner_id=user.uid)
    legacy = bool(store().rows('legacy_owners', id=user.uid))
    return {'shop': flat(shops[0]) if shops else None, 'studio_access': bool(shops) or legacy,
            'legacy_owner': legacy, 'admin': user.uid in {uid.strip() for uid in os.getenv('ADMIN_UIDS', '').split(',') if uid.strip()}}


@router.put('/owner/shop')
def onboard(body: ShopBody, user: AuthUser = Depends(require_verified_user)):
    if 'google.com' not in user.providers or not user.email_verified or not re.fullmatch(r'\+[1-9]\d{7,14}', user.phone):
        raise HTTPException(403, 'Link Google and verify your phone on this same account first.')
    if not body.lead_consent:
        raise HTTPException(422, 'Please agree to store your shop contact details.')
    old = store().rows('shops', owner_id=user.uid)
    sid = key('shop', user.uid)
    slug = old[0]['data']['slug'] if old else (re.sub('[^a-z0-9]+', '-', body.name.lower()).strip('-')[:40] or 'jewellery') + '--' + sid
    data = {**(old[0]['data'] if old else {}), 'name': body.name, 'slug': slug, 'colour': body.colour, 'published': body.published}
    shop = record('shops', sid, user.uid, sid, data)
    lead = record('owner_leads', sid, user.uid, user.uid, {'name': user.name, 'email': user.email, 'phone': user.phone, 'shop_name': body.name, 'consent_version': 'shop-contact-v1', 'verified_at': int(time.time())})
    result = store().onboard(shop, lead, user.phone)
    if result['conflict']:
        raise HTTPException(409, 'This number is linked to another shop account. Sign in to that account; no accounts were merged.')
    return flat(shop)


@router.put('/owner/storefront')
def update_storefront(body: StorefrontBody, user: AuthUser = Depends(require_verified_user)):
    shop = own_shop(user)
    shop['data']['details'] = body.model_dump(include={'description', 'address', 'opening_hours', 'contact_phone'})
    old_rates = shop['data'].get('gold_rates')
    rates = {'rate_22k': str(body.rate_22k) if body.rate_22k is not None else None,
             'rate_24k': str(body.rate_24k) if body.rate_24k is not None else None,
             'date': body.rate_date.isoformat()} if body.rate_date else None
    if rates:
        unchanged = old_rates and all(old_rates.get(k) == v for k, v in rates.items())
        rates['updated_at'] = old_rates['updated_at'] if unchanged else int(time.time())
    shop['data']['gold_rates'] = rates
    store().put('shops', shop)
    return flat(shop)


@router.get('/owner/catalog')
def owner_catalog(user: AuthUser = Depends(require_verified_user)):
    shop = own_shop(user)
    products = catalog_products(shop)
    active_ids = {row['id'] for row in products}
    collections = [{**flat(row), 'product_ids': [pid for pid in row['data']['product_ids'] if pid in active_ids]}
                   for row in store().rows('collections', shop_id=shop['id']) if row['data'].get('kind') != 'catalog_layout']
    return {'shop': flat(shop), 'products': [flat(row) for row in products], 'collections': collections}


@router.put('/owner/catalog/order')
def reorder_catalog(body: CatalogOrderBody, user: AuthUser = Depends(require_verified_user)):
    shop = own_shop(user)
    ids = body.product_ids
    if len(ids) != len(set(ids)):
        raise HTTPException(422, 'Each product must appear once in the catalog order.')
    current = {row['id'] for row in catalog_products(shop)}
    if set(ids) - current:
        raise HTTPException(404, 'One or more products are no longer in your catalog.')
    if current - set(ids):
        raise HTTPException(409, 'Your catalog changed. Reload it before rearranging.')
    # A separate private layout record avoids overwriting concurrent shop/rate edits.
    store().put('collections', record('collections', shop['id'], user.uid, key('catalog-order', shop['id']),
        {'kind': 'catalog_layout', 'name': 'Catalog order', 'product_ids': ids, 'published': False}))
    return {'product_ids': ids}


@router.post('/owner/products')
def save_product(body: ProductBody, user: AuthUser = Depends(require_verified_user)):
    from app.main import DB_PATH, UPLOAD_DIR, GENERATED_DIR
    shop = own_shop(user)
    repo = get_repository(DB_PATH)
    job = repo.get_job(body.job_id, user.uid)
    if not job or job['status'] != 'completed':
        raise HTTPException(422, 'Choose one of your completed generated images.')
    pid = key(shop['id'], body.job_id)
    old = store().rows('products', id=pid, shop_id=shop['id'])
    asset = 'catalog-' + pid
    files = get_files(UPLOAD_DIR, GENERATED_DIR)
    if not old:
        try:
            content = files.read(files.location(user.uid, body.job_id, 'result.png'))
        except FileNotFoundError:
            raise HTTPException(404, 'This generated image is no longer available.')
        files.save_output(user.uid, asset, content)
    data = {'job_id': body.job_id, 'name': body.name, 'category': body.category,
            'price': str(body.price) if body.price is not None else None, 'published': body.published, 'asset': asset}
    row = record('products', shop['id'], user.uid, pid, data)
    store().put('products', row)
    return flat(row)


@router.patch('/owner/products/{pid}')
def edit_product(pid: str, body: ProductBody, user: AuthUser = Depends(require_verified_user)):
    shop = own_shop(user)
    old = owned_record('products', shop, pid)
    if old['data'].get('removed'):
        raise HTTPException(404, 'This product was removed from the catalog.')
    if body.job_id != old['data']['job_id']:
        raise HTTPException(422, 'The source image cannot be replaced. Add a new product instead.')
    old['data'].update(name=body.name, category=body.category, price=str(body.price) if body.price is not None else None, published=body.published)
    store().put('products', old)
    return flat(old)


@router.delete('/owner/products/{pid}', status_code=204)
def remove_product(pid: str, user: AuthUser = Depends(require_verified_user)):
    shop = own_shop(user)
    item = owned_record('products', shop, pid)
    if not item['data'].get('removed'):
        item['data'].update(removed=True, published=False)
        store().put('products', item)
    return Response(status_code=204)


@router.get('/owner/products/{pid}/image')
def owner_image(pid: str, user: AuthUser = Depends(require_verified_user)):
    from app.main import image_response, UPLOAD_DIR, GENERATED_DIR
    shop = own_shop(user)
    row = owned_record('products', shop, pid)
    if row['data'].get('removed'):
        raise HTTPException(404, 'This product was removed from the catalog.')
    files = get_files(UPLOAD_DIR, GENERATED_DIR)
    return image_response(files.location(user.uid,row['data']['asset'],'result.png'))


@router.put('/owner/collections/{cid}')
def save_collection(cid: str, body: CollectionBody, user: AuthUser = Depends(require_verified_user)):
    if not re.fullmatch('[a-zA-Z0-9_-]{1,80}', cid):
        raise HTTPException(422, 'Invalid collection reference.')
    shop = own_shop(user)
    for pid in body.product_ids:
        if owned_record('products', shop, pid)['data'].get('removed'):
            raise HTTPException(404, 'A selected product was removed from your catalog.')
    # Prefixing the identifier avoids cross-shop upsert collisions.
    row = record('collections', shop['id'], user.uid, key(shop['id'], cid), {'key': cid, 'name': body.name, 'product_ids': list(dict.fromkeys(body.product_ids)), 'published': body.published})
    store().put('collections', row)
    return flat(row)


@router.get('/owner/customers')
def owner_customers(user: AuthUser = Depends(require_verified_user)):
    shop = own_shop(user)
    return {'customers': [flat(row) for row in store().rows('shop_customers', shop_id=shop['id'])], 'callbacks': [flat(row) for row in store().rows('callbacks', shop_id=shop['id'])]}


@router.patch('/owner/callbacks/{cid}')
def callback_status(cid: str, body: StatusBody, user: AuthUser = Depends(require_verified_user)):
    shop = own_shop(user)
    row = owned_record('callbacks', shop, cid)
    row['data']['status'] = body.status
    store().put('callbacks', row)
    return flat(row)


@router.get('/owner/share-link')
def shop_share_link(collection: str | None = None, user: AuthUser = Depends(require_verified_user)):
    return shop_share_details(own_shop(user), collection)


@router.get('/owner/qr')
def shop_qr(collection: str | None = None, user: AuthUser = Depends(require_verified_user)):
    details = shop_share_details(own_shop(user), collection)
    if not details['can_share']:
        raise HTTPException(503, details['reason'])
    output = BytesIO()
    qrcode.make(details['url']).save(output, format='PNG')
    return Response(output.getvalue(), media_type='image/png', headers={'Content-Disposition': 'attachment; filename="shop-qr.png"'})


@router.get('/public/{slug}')
def catalog(slug: str, request: Request, collection: str | None = None):
    return public_catalog_response(request, catalog_cache_key('catalog', slug, collection),
                                   lambda: json.dumps(catalog_data(slug, collection), separators=(',', ':')).encode(), 'application/json')


def catalog_data(slug, collection=None):
    shop = public_shop(slug)
    products = [row for row in catalog_products(shop) if row['data']['published']]
    collections = [row for row in store().rows('collections', shop_id=shop['id']) if row['data']['published']]
    selected = None
    if collection:
        selected = next((row for row in collections if row['id'] == collection), None)
        if selected is None:
            raise HTTPException(404, 'This collection is not published.')
        products = [row for row in products if row['id'] in selected['data']['product_ids']]
        products.sort(key=lambda row: selected['data']['product_ids'].index(row['id']))
    # Public shop fields are explicit: never expose owner leads or verified contact claims.
    public = {'id': shop['id'], **{k: shop['data'][k] for k in ('name', 'slug', 'colour', 'published')},
              'details': shop['data'].get('details', {}), 'gold_rates': shop['data'].get('gold_rates')}
    return {'shop': public, 'collection': {'id': selected['id'], 'name': selected['data']['name']} if selected else None,
            'products': [{'id': row['id'], **{k: row['data'][k] for k in ('name','category','price')}} for row in products],
            'collections': [{'id': row['id'], 'name': row['data']['name']} for row in collections]}


@router.get('/public/{slug}/images/{pid}')
def catalog_image(slug: str, pid: str, request: Request):
    def read_image():
        from app.main import UPLOAD_DIR, GENERATED_DIR
        shop = public_shop(slug)
        row = public_product(shop, pid)
        files = get_files(UPLOAD_DIR, GENERATED_DIR)
        try:
            return files.read(files.location(shop['owner_id'], row['data']['asset'], 'result.png'))
        except FileNotFoundError:
            raise HTTPException(404, 'Image is not available.') from None
    return public_catalog_response(request, catalog_cache_key('image', slug, pid), read_image, 'image/png')


@router.get('/public/{slug}/icon/{size}.png')
def app_icon(slug: str, size: int):
    shop = public_shop(slug)
    if size not in (192, 512):
        raise HTTPException(404)
    def render_icon():
        image = Image.new('RGB', (size, size), shop['data']['colour'])
        draw = ImageDraw.Draw(image)
        initial = next((c.upper() for c in shop['data']['name'] if c.isascii() and c.isalnum()), 'J')
        draw.text((size / 2, size / 2), initial, fill='#fffaf0', anchor='mm', font=ImageFont.load_default(size=int(size * .5)))
        output = BytesIO()
        image.save(output, format='PNG')
        return output.getvalue()

    # Publication is checked above on every request, even when the render is cached.
    cached = public_cached_bytes(('shop-icon', shop['id'], shop['data']['name'], shop['data']['colour'], size), render_icon, icon_cache)
    return Response(cached.body, media_type='image/png')


@router.get('/public/{slug}/manifest.webmanifest')
def manifest(slug: str):
    shop = public_shop(slug)
    path = web_origin() + '/shop/' + slug + '/'
    api = os.getenv('PUBLIC_API_ORIGIN', 'http://127.0.0.1:8000').rstrip('/')
    if os.getenv('APP_ENV') == 'production' and (urlparse(api).scheme != 'https' or not urlparse(api).netloc):
        raise HTTPException(503, 'The public API address is not configured.')
    data = {'id': path, 'name': shop['data']['name'], 'short_name': shop['data']['name'][:20], 'start_url': path, 'scope': path, 'display': 'standalone',
            'theme_color': shop['data']['colour'], 'background_color': '#f8f6f0',
            'icons': [{'src': api+'/suite/public/'+slug+'/icon/'+str(size)+'.png', 'sizes':f'{size}x{size}', 'type':'image/png', 'purpose':'any maskable'} for size in (192,512)]}
    return Response(json.dumps(data), media_type='application/manifest+json')


def phone_user(user):
    if not re.fullmatch(r'\+[1-9]\d{7,14}', user.phone):
        raise HTTPException(403, 'Verify your phone number to save items or request a callback.')


def member(shop, user):
    phone_user(user)
    rows = store().rows('shop_customers', shop_id=shop['id'], owner_id=user.uid)
    if not rows:
        raise HTTPException(403, 'Please confirm your details for this shop first.')
    return rows[0]


@router.put('/customer/{slug}/profile')
def customer_signup(slug: str, body: CustomerBody, user: AuthUser = Depends(require_verified_user)):
    phone_user(user)
    shop = public_shop(slug)
    if not body.consent:
        raise HTTPException(422, 'Agree to share your details with this shop and Jewel Studio.')
    row = record('shop_customers',shop['id'],user.uid,key(shop['id'],user.uid), {'name': body.name,'phone':user.phone,'consent_version':'shop-customer-v1','consented_at':int(time.time()),'marketing':body.marketing})
    store().put('shop_customers', row)
    return flat(row)


@router.get('/customer/{slug}/me')
def customer_state(slug: str, user: AuthUser = Depends(require_verified_user)):
    shop = public_shop(slug)
    phone_user(user)
    customers = store().rows('shop_customers', shop_id=shop['id'], owner_id=user.uid)
    visible = {row['id'] for row in store().rows('products',shop_id=shop['id']) if row['data']['published']}
    return {'profile': flat(customers[0]) if customers else None, 'favourites': [r['data']['product_id'] for r in store().rows('favourites',shop_id=shop['id'],owner_id=user.uid) if r['data']['product_id'] in visible],
            'callbacks': [flat(r) for r in store().rows('callbacks',shop_id=shop['id'],owner_id=user.uid)]}


@router.put('/customer/{slug}/favourites/{pid}')
def favourite(slug: str, pid: str, user: AuthUser = Depends(require_verified_user)):
    shop = public_shop(slug)
    member(shop,user)
    public_product(shop,pid)
    store().put('favourites',record('favourites',shop['id'],user.uid,key(shop['id'],user.uid,pid),{'product_id':pid}),ignore=True)
    return {'saved':True}


@router.delete('/customer/{slug}/favourites/{pid}',status_code=204)
def remove_favourite(slug: str, pid: str, user: AuthUser = Depends(require_verified_user)):
    shop = public_shop(slug)
    member(shop,user)
    store().remove('favourites',shop_id=shop['id'],owner_id=user.uid,id=key(shop['id'],user.uid,pid))
    return Response(status_code=204)


@router.post('/customer/{slug}/callbacks/{pid}')
def request_callback(slug: str, pid: str, body: CallbackBody, user: AuthUser = Depends(require_verified_user)):
    shop = public_shop(slug)
    customer = member(shop,user)
    product = public_product(shop,pid)
    row = record('callbacks',shop['id'],user.uid,key(shop['id'],user.uid,body.request_key), {'product_id':pid,'product_name':product['data']['name'],'name':customer['data']['name'],'phone':user.phone,'status':'New','requested_at':int(time.time())})
    old = store().rows('callbacks',id=row['id'],shop_id=shop['id'],owner_id=user.uid)
    if old and old[0]['data']['product_id'] != pid:
        raise HTTPException(409, 'This request reference was used for another item.')
    if store().callback(row)['limited']:
        raise HTTPException(429, 'You can request up to five callbacks per shop in 24 hours.')
    saved = store().rows('callbacks',id=row['id'],shop_id=shop['id'],owner_id=user.uid)
    if saved and saved[0]['data']['product_id'] != pid:
        raise HTTPException(409, 'This request reference was used for another item.')
    return {'requested':True}


@router.get('/admin/leads')
def admin_leads(user: AuthUser = Depends(require_verified_user)):
    if user.uid not in {uid.strip() for uid in os.getenv('ADMIN_UIDS','').split(',') if uid.strip()}:
        raise HTTPException(403,'Administrator access required.')
    shops = {r['id']:r['data']['name'] for r in store().rows('shops')}
    return {'owners':[flat(r) for r in store().rows('owner_leads')], 'customers':[{**flat(r),'shop_name':shops.get(r['shop_id'],'Shop')} for r in store().rows('shop_customers')]}
