"""Share a production build through a temporary tunnel, with real Firebase auth."""
import json
import argparse
import os
from pathlib import Path
import re
import shutil
import socket
import secrets
import subprocess
import sys
import time
from urllib.request import urlopen

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / 'backend/backups/temporary-share'


def wait_ready(url, process, attempts=120):
    for _ in range(attempts):
        if process.poll() is not None:
            raise RuntimeError('Service stopped; inspect temporary-share logs locally.')
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(.5)
    raise RuntimeError('Service startup timed out.')


def live_settings(backend):
    # The configured platform operator can test while the pilot roster is empty.
    roster = backend.get('PILOT_ALLOWED_UIDS', '').strip() or backend.get('ADMIN_UIDS', '')
    invited = sorted({uid.strip() for uid in roster.split(',') if uid.strip()})
    if not 1 <= len(invited) <= 10:
        raise RuntimeError('Set PILOT_ALLOWED_UIDS to one to ten real Firebase UIDs.')
    if not backend.get('OPENAI_API_KEY', '').strip():
        raise RuntimeError('Configure OPENAI_API_KEY in backend/.env before enabling live images.')
    return dict(GENERATION_MODE='real', GENERATION_SUBMISSIONS_ENABLED='1',
                PILOT_ALLOWED_UIDS=','.join(invited), DAILY_USER_LIMIT='0', DAILY_GLOBAL_LIMIT='50',
                ACTIVE_USER_LIMIT='1', SUBMISSION_INTERVAL_SECONDS='15', GENERATION_UPLOAD_CONCURRENCY='10',
                IMAGE_PROVIDER_CONCURRENCY='1', IMAGE_PROVIDER_INTERVAL_SECONDS='6', CATALOG_MODE='staff',
                CATALOG_STAFF_UIDS='', ADMIN_UIDS='', IMAGE_RETENTION_DAYS='30')


WHATSAPP_SETTINGS = ('WHATSAPP_ACCESS_TOKEN', 'WHATSAPP_PHONE_NUMBER_ID', 'WHATSAPP_APP_SECRET', 'WHATSAPP_VERIFY_TOKEN')


def check_cloud_schema(live, premium_test=False, whatsapp=False):
    from app.supabase_backend import DataStoreError, SupabaseAPI, SupabaseRepository

    cloud = SupabaseAPI()
    cloud.rows('jobs', {'select': 'batch_id,source_ready', 'limit': '0'})
    if live:
        for table, fields, migration in (
            ('generation_dispatch', 'id,next_at', '008_provider_queue.sql'),
            ('shop_entitlements', 'shop_id,expires_at', '009_premium_catalog.sql'),
            ('jobs', 'photo_check', '010_studio_photo_check.sql'),
        ):
            try:
                cloud.rows(table, {'select': fields, 'limit': '0'})
            except DataStoreError as error:
                if error.status_code not in (400, 404):
                    raise
                raise RuntimeError(f'Supabase schema is missing {migration}. Apply the pending migrations in order.') from None
        wallets = cloud.rows('wallets', {'select': 'owner_id', 'limit': '1'})
        if wallets and SupabaseRepository().get_wallet(wallets[0]['owner_id']).get('welcome_credits') != 5:
            raise RuntimeError('Apply 011_welcome_five.sql before sharing live images.')
        SupabaseRepository().initialize()
    if premium_test:
        try:
            cloud.rows('owner_subscriptions', {'select': 'owner_id', 'limit': '0'})
        except DataStoreError as error:
            if error.status_code not in (400, 404):
                raise
            raise RuntimeError('Apply 018_owner_subscriptions.sql in Supabase before using --premium-test.') from None
    if whatsapp:
        try:
            from app.whatsapp_store import SupabaseWhatsAppStore
            SupabaseWhatsAppStore().check_schema()
        except DataStoreError as error:
            if error.status_code not in (400, 404):
                raise
            raise RuntimeError('Apply 019_whatsapp_accounts.sql in Supabase before using --whatsapp.') from None
    if cloud.rows('jobs', {'select': 'job_id', 'status': 'in.(received,queued,processing)', 'limit': '1'}):
        raise RuntimeError('Finish existing cloud requests before starting the sharing worker.')


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--demo', action='store_true', help='Separate demo shops; no real Google/phone signup or image calls.')
    modes.add_argument('--real-images', action='store_true', help='Enable billed image calls for allowlisted, verified Firebase accounts.')
    parser.add_argument('--email-only', action='store_true', help='Use verified email instead of phone for the live pilot.')
    parser.add_argument('--premium-test', action='store_true', help='Free 30-day test Premium subscriptions and shop setup on this link. No payment.')
    parser.add_argument('--whatsapp', action='store_true', help='Run the WhatsApp bot on this link with the Meta settings from backend/.env (needs SQL 019).')
    args = parser.parse_args()
    if args.premium_test and args.demo:
        parser.error('--premium-test cannot be used with --demo.')
    if args.whatsapp and args.demo:
        parser.error('--whatsapp cannot be used with --demo.')
    if args.email_only and not args.real_images:
        parser.error('--email-only requires --real-images.')
    RUNTIME.mkdir(parents=True, exist_ok=True)
    connector = RUNTIME / 'cloudflared.exe'
    if not connector.is_file():
        raise RuntimeError('Install official cloudflared at backend/backups/temporary-share/cloudflared.exe.')
    node = shutil.which('node')
    if not node:
        raise RuntimeError('Node.js is required.')
    for port in (8787, 8002):
        with socket.socket() as connection:
            connection.settimeout(.2)
            if connection.connect_ex(('127.0.0.1', port)) == 0:
                raise RuntimeError(f'Port {port} is already in use.')
    inherited = os.environ.copy()
    backend_settings = {k: v for k, v in dotenv_values(ROOT / 'backend/.env').items() if v is not None}
    backend = {**inherited, **backend_settings}
    frontend = {k: v for k, v in dotenv_values(ROOT / '.env').items() if k.startswith('VITE_') and v is not None}
    project = backend.get('FIREBASE_PROJECT_ID', '')
    if not project or project.startswith('demo-') or frontend.get('VITE_FIREBASE_PROJECT_ID') != project:
        raise RuntimeError('Matching real Firebase projects are required.')
    if not args.demo and backend.get('DATA_BACKEND') != 'supabase':
        raise RuntimeError('Public sharing requires the configured Supabase backend.')
    admin = Path(backend.get('GOOGLE_APPLICATION_CREDENTIALS', ''))
    if not admin.is_file():
        raise RuntimeError('Configure Firebase Admin credentials outside the repository.')
    image_settings = live_settings(backend) if args.real_images else dict(GENERATION_MODE='mock', OPENAI_API_KEY='')
    backend.update(image_settings)
    if args.whatsapp:
        missing = [name for name in WHATSAPP_SETTINGS if not backend.get(name, '').strip()]
        if missing:
            raise RuntimeError('Set ' + ', '.join(missing) + ' in backend/.env before using --whatsapp.')
    else:
        # Without --whatsapp the bot stays off and webhooks are refused.
        backend.update(dict.fromkeys(WHATSAPP_SETTINGS, ''))
    if args.premium_test:
        # Only this launcher sets the share flag; Render and other deployments keep subscriptions off.
        backend.update(PREMIUM_SUBSCRIPTION_MODE='mock', PREMIUM_TEST_ON_TEMPORARY_SHARE='1', CATALOG_MODE='public')
    else:
        backend.update(PREMIUM_SUBSCRIPTION_MODE='off', PREMIUM_TEST_ON_TEMPORARY_SHARE='')
    # Check the database before allocating a temporary hostname.
    try:
        os.environ.update(backend)
        if not args.demo:
            check_cloud_schema(args.real_images, args.premium_test, args.whatsapp)
    finally:
        os.environ.clear()
        os.environ.update(inherited)
    children, handles = [], []
    added_domain = False
    session = None

    def start(name, command, cwd, env):
        handle = (RUNTIME / (name + '.log')).open('w', encoding='utf-8')
        handles.append(handle)
        child = subprocess.Popen(command, cwd=cwd, env=env, stdout=handle, stderr=subprocess.STDOUT)
        children.append(child)
        return child

    try:
        tunnel = start('tunnel', [str(connector), 'tunnel', '--no-autoupdate', '--protocol', 'http2', '--url', 'http://127.0.0.1:8787'], ROOT, os.environ.copy())
        origin = None
        for _ in range(120):
            log = (RUNTIME / 'tunnel.log').read_text(encoding='utf-8', errors='replace')
            match = re.search(r'https://[a-z0-9-]+\.trycloudflare\.com', log)
            if match:
                origin = match.group()
                break
            if tunnel.poll() is not None:
                raise RuntimeError('Tunnel stopped; inspect tunnel.log.')
            time.sleep(.5)
        if not origin:
            raise RuntimeError('Could not obtain a public tunnel address.')
        from google.oauth2 import service_account
        from google.auth.transport.requests import AuthorizedSession
        credentials = service_account.Credentials.from_service_account_file(
            str(admin), scopes=['https://www.googleapis.com/auth/cloud-platform'])
        session = AuthorizedSession(credentials)
        config_url = 'https://identitytoolkit.googleapis.com/admin/v2/projects/' + project + '/config'
        response = session.get(config_url, timeout=30)
        if not response.ok:
            raise RuntimeError('Firebase domain configuration requires console access (HTTP ' + str(response.status_code) + ').')
        domains = response.json().get('authorizedDomains', [])
        hostname = origin.split('//')[1]
        # Remove the hostname this launcher added last time if that run was stopped by force.
        previous_file = RUNTIME / 'address.txt'
        previous = previous_file.read_text(encoding='utf-8').strip().split('//')[-1] if previous_file.is_file() else ''
        if previous.endswith('.trycloudflare.com') and previous != hostname and previous in domains:
            domains = [item for item in domains if item != previous]
            cleanup = session.patch(config_url, params={'updateMask': 'authorizedDomains'}, json={'authorizedDomains': domains}, timeout=30)
            if not cleanup.ok:
                print('Remove the expired temporary hostname from Firebase authorized domains.', file=sys.stderr)
        if hostname not in domains:
            response = session.patch(config_url, params={'updateMask': 'authorizedDomains'},
                                     json={'authorizedDomains': domains + [hostname]}, timeout=30)
            if not response.ok:
                raise RuntimeError('Add the temporary hostname in Firebase Authentication authorized domains.')
            added_domain = True
        backend.update(APP_ENV='production', PUBLIC_DEMO_MODE='0', FIREBASE_AUTH_EMULATOR_HOST='',
                       PILOT_EMAIL_ONLY='1' if args.email_only else '0',
                       JOB_EXECUTOR='inline', CHECKOUT_ENABLED='0', CHECKOUT_LIVE_APPROVED='0',
                       RAZORPAY_KEY_ID='', RAZORPAY_KEY_SECRET='', RAZORPAY_WEBHOOK_SECRET='',
                       CELERY_BROKER_URL='', REDIS_CACHE_URL='', ALLOWED_ORIGINS=origin,
                       PUBLIC_WEB_ORIGIN=origin, PUBLIC_API_ORIGIN=origin)
        api_directory = ROOT / 'backend'
        if args.demo:
            api_directory = RUNTIME / 'demo-data'
            api_directory.mkdir(exist_ok=True)
            backend.update(APP_ENV='shared_demo', PUBLIC_DEMO_MODE='1',
                           PUBLIC_DEMO_SCOPE=secrets.token_hex(24), DATA_BACKEND='sqlite',
                           SUPABASE_URL='', SUPABASE_SECRET_KEY='', ADMIN_UIDS='',
                           PILOT_ALLOWED_UIDS='', **dict.fromkeys(WHATSAPP_SETTINGS, ''),
                           PYTHONPATH=str(ROOT / 'backend'))
        # Vite receives only public Firebase settings, never backend credentials.
        private_keys = set(backend_settings) | {'OPENAI_API_KEY', 'SUPABASE_SECRET_KEY', 'GOOGLE_APPLICATION_CREDENTIALS', 'FIREBASE_AUTH_EMULATOR_HOST', *WHATSAPP_SETTINGS, 'CELERY_BROKER_URL', 'REDIS_CACHE_URL'}
        build_env = {k: v for k, v in inherited.items() if k not in private_keys}
        web_dist = RUNTIME / 'web-dist'
        build_env.update(frontend, VITE_API_URL='/api', VITE_SITE_URL=origin,
                         VITE_FIREBASE_AUTH_EMULATOR_URL='', VITE_SHARED_DEMO='true' if args.demo else '',
                         VITE_PILOT_EMAIL_ONLY='true' if args.email_only else '',
                         JEWEL_BUILD_OUTPUT_DIR=str(web_dist))
        npm = shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
        subprocess.run([npm, 'run', 'build'], cwd=ROOT, env=build_env, check=True)
        config = RUNTIME / 'preview.mjs'
        config.write_text('const config = ' + json.dumps({
            'root': str(ROOT), 'build': {'outDir': str(web_dist)}, 'preview': {'host': '127.0.0.1', 'port': 8787,
            'strictPort': True, 'allowedHosts': [origin.split('//')[1]],
            'proxy': {'/api': {'target': 'http://127.0.0.1:8002'},
                      '/suite/public/': {'target': 'http://127.0.0.1:8002'}}}
        }) + '\nconfig.preview.proxy["/api"].rewrite = p => p.replace(/^\\/api(?=\\/|$)/, "")\nexport default config\n', encoding='utf-8')
        api = start('api', [sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8002', '--no-access-log'], api_directory, backend)
        wait_ready('http://127.0.0.1:8002/health', api)
        web = start('web', [node, str(ROOT / 'node_modules/vite/bin/vite.js'), 'preview', '--config', str(config)], ROOT, build_env)
        wait_ready('http://127.0.0.1:8787/', web)
        # New quick-tunnel hostnames can take a few minutes to resolve.
        wait_ready(origin + '/api/health', tunnel, attempts=360)
        with urlopen(origin + '/api/generation-settings', timeout=15) as response:
            if json.load(response).get('mode') != image_settings['GENERATION_MODE']:
                raise RuntimeError('The public API did not start in the requested generation mode.')
        (RUNTIME / 'address.txt').write_text(origin, encoding='utf-8')
        print('PUBLIC WEBSITE: ' + origin, flush=True)
        print('Firebase hostname authorized. Ctrl+C stops sharing.', flush=True)
        print('Live images enabled for invited accounts; image calls are billed.' if args.real_images else 'Mock generation.', flush=True)
        if args.premium_test:
            print('Premium test subscriptions enabled: free 30 days, no payment.', flush=True)
        if args.whatsapp:
            # Quick-tunnel hostnames change every run: update the Meta callback URL each time.
            print('WHATSAPP WEBHOOK (paste into Meta, then Verify and save): ' + origin + '/api/webhooks/whatsapp', flush=True)
        if args.demo:
            print('Try demo enabled: separate test shops, two-hour sessions, 30 sessions per run.', flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(1)
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
        for handle in handles:
            handle.close()
        if added_domain and session is not None:
            try:
                response = session.get(config_url, timeout=15)
                if response.ok:
                    current = response.json().get('authorizedDomains', [])
                    session.patch(config_url, params={'updateMask': 'authorizedDomains'},
                                  json={'authorizedDomains': [item for item in current if item != hostname]}, timeout=15)
            except Exception:
                print('Remove the expired temporary hostname from Firebase authorized domains.', file=sys.stderr)


if __name__ == '__main__':
    # app imports resolve without changing the backend's relative storage paths.
    sys.path.insert(0, str(ROOT / 'backend'))
    try:
        main()
    except KeyboardInterrupt:
        print('Sharing stopped.')
    except Exception as error:
        print('Sharing could not start: ' + type(error).__name__ + ': ' + str(error), file=sys.stderr)
        sys.exit(1)
