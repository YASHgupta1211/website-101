"""Bounded public demos: signed Firebase sessions, isolated local data, no SMS."""
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from contextlib import closing

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/demo', tags=['Isolated demo'])
_lock = threading.Lock()
_issued = 0
_demo_uids = []


def demo_enabled():
    return os.getenv('PUBLIC_DEMO_MODE') == '1' and os.getenv('APP_ENV') == 'shared_demo'


def validate_demo():
    if not demo_enabled():
        raise ValueError('Public demo mode requires APP_ENV=shared_demo.')
    if (os.getenv('DATA_BACKEND') != 'sqlite' or os.getenv('GENERATION_MODE') != 'mock'
            or os.getenv('OPENAI_API_KEY') or os.getenv('SUPABASE_SECRET_KEY')
            or os.getenv('FIREBASE_AUTH_EMULATOR_HOST') or os.getenv('ADMIN_UIDS')
            or not os.getenv('PUBLIC_DEMO_SCOPE') or os.getenv('JOB_EXECUTOR', 'inline') != 'inline'):
        raise ValueError('Public demos require isolated SQLite, mock images and real signed authentication.')
    expected = Path(__file__).resolve().parents[1] / 'backups/temporary-share/demo-data'
    if Path.cwd().resolve() != expected.resolve():
        raise ValueError('Public demos must run in the dedicated ignored demo-data directory.')


def seed_workspace(uid, expires_at):
    from app.main import DB_PATH
    from app.persistence import get_repository
    from app.routers.suite import key, record
    from app.suite_store import SuiteStore
    repository = get_repository(DB_PATH)
    repository.save_profile(uid, 'Demo Seller', 'My Demo Shop')
    shop_id = key('shop', uid)
    shop = record('shops', shop_id, uid, shop_id, {
        'name': 'My Demo Shop', 'slug': 'demo-shop--' + shop_id,
        'colour': '#516343', 'published': False,
        'details': {'description': 'A sample shop for trying Jewel Studio.'},
    })
    SuiteStore(DB_PATH).put('shops', shop)
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.execute('INSERT INTO shop_entitlements(shop_id,expires_at) VALUES (?,?)', (shop_id, expires_at))
        connection.execute('INSERT INTO wallets(owner_id,balance) VALUES (?,10)', (uid,))
        connection.execute("INSERT INTO wallet_entries(entry_id,owner_id,amount,kind) VALUES (?,?,10,'demo')", ('demo:' + uid, uid))
    save_catalog_sample(uid, 'demo_sample_' + secrets.token_hex(12), public_demo=True)


def seed_local_catalog_sample(uid):
    from uuid import NAMESPACE_URL, uuid5

    save_catalog_sample(uid, str(uuid5(NAMESPACE_URL, 'jewel-local-sample:' + uid)))


def save_catalog_sample(uid, job_id, public_demo=False):
    from io import BytesIO
    from PIL import Image
    from app.main import DB_PATH, UPLOAD_DIR, GENERATED_DIR
    from app.persistence import get_repository
    from app.supabase_backend import get_files

    # The local guest may retry or open the catalog in two tabs.
    with _lock:
        repository = get_repository(DB_PATH)
        if repository.get_job(job_id):
            return
        assets = Path(__file__).resolve().parents[2] / 'public/images'
        original = BytesIO()
        with Image.open(assets / 'example-jewellery-upload.webp') as image:
            image.convert('RGB').save(original, format='PNG')
        files = get_files(UPLOAD_DIR, GENERATED_DIR)
        location = files.save_source(uid, job_id, original.getvalue())
        files.save_output(uid, job_id, (assets / 'example-model-result.png').read_bytes())
        repository.create_job({
            'job_id': job_id, 'owner_id': uid, 'status': 'completed', 'image_path': location,
            'filename': 'Jewel Studio sample image', 'created_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'submitted_at': int(time.time()) - 60 if public_demo else 0,
            'generation_mode': 'real' if public_demo else 'mock', 'source_ready': 1, 'preferences_json': '{"model_type":"Female"}',
        })


@router.post('/session')
def demo_session(request: Request):
    global _issued
    if not demo_enabled():
        raise HTTPException(404, 'Not found.')
    validate_demo()
    if request.headers.get('origin') != os.getenv('PUBLIC_WEB_ORIGIN'):
        raise HTTPException(403, 'Open the demo from its website.')
    with _lock:
        if _issued >= 30:
            raise HTTPException(429, 'This demo has reached its test-session limit. Please contact the owner.')
        _issued += 1
    from firebase_admin import auth
    from app.auth import firebase_app
    uid = 'demo-preview-' + secrets.token_hex(16)
    expires_at = int(time.time()) + 7200
    token = auth.create_custom_token(uid, {
        'demo_scope': os.environ['PUBLIC_DEMO_SCOPE'], 'demo_until': expires_at,
    }, app=firebase_app())
    seed_workspace(uid, expires_at)
    _demo_uids.append(uid)
    from fastapi.responses import JSONResponse
    return JSONResponse({'token': token.decode()}, headers={'Cache-Control': 'private, no-store'})


def cleanup_demo_accounts():
    """Remove only synthetic identities issued by this process on normal shutdown."""
    if demo_enabled() and _demo_uids:
        from firebase_admin import auth
        from app.auth import firebase_app
        try:
            auth.delete_users(list(_demo_uids), app=firebase_app())
        except Exception:
            # Do not leak provider messages or identity details in logs.
            import logging
            logging.getLogger(__name__).warning('Demo identity cleanup needs operator review.')
