"""Isolated demo sign-in/storage; live image calls require --real-images."""
import json
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_ROOT = ROOT / 'backend' / 'backups' / 'free-test-runtime'
PROJECT = 'demo-jewel-free-test'
# Fixed fictional account the local website signs into automatically (emulator only).
# Keep in step with signInLocalDevAccount in src/firebase.ts.
DEV_UID, DEV_EMAIL, DEV_PHONE = 'local-dev-owner', 'dev-owner@example.invalid', '+16505550100'


def available(port):
    for family, host in ((socket.AF_INET, '127.0.0.1'), (socket.AF_INET6, '::1')):
        try:
            with socket.socket(family) as connection:
                if connection.connect_ex((host, port)) == 0:
                    return False
        except OSError:
            pass
    return True


def ready(url, process):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('A demo service stopped. Check backend/backups/free-test-runtime logs.')
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(.5)
    raise RuntimeError('Demo service did not start. Check backend/backups/free-test-runtime logs.')


def seed_dev_account():
    # 'Bearer owner' is the Auth emulator's own admin token; it never reaches a real Firebase project.
    base = 'http://127.0.0.1:9099/identitytoolkit.googleapis.com/v1/projects/' + PROJECT

    def call(path, body):
        request = Request(base + path, data=json.dumps(body).encode(), method='POST',
                          headers={'Content-Type': 'application/json', 'Authorization': 'Bearer owner'})
        with urlopen(request, timeout=10) as response:
            return json.load(response)
    try:
        call('/accounts', {'localId': DEV_UID, 'email': DEV_EMAIL, 'emailVerified': True, 'displayName': 'Local tester'})
    except HTTPError as error:
        if b'DUPLICATE_LOCAL_ID' not in error.read():
            raise
    try:
        call('/accounts:update', {'localId': DEV_UID, 'emailVerified': True, 'phoneNumber': DEV_PHONE})
    except HTTPError:
        pass  # Another local account already uses the phone; email sign-in still works.


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--real-images', action='store_true', help='Use the existing backend image API key; calls are billed.')
    parser.add_argument('--resume', type=Path, help='Resume an existing demo runtime under backend/backups/free-test-runtime.')
    parser.add_argument('--guest', action='store_true', help='Skip sign-in for isolated mock testing.')
    parser.add_argument('--sign-in', action='store_true', help='Show the sign-in screen instead of signing in the local test account automatically.')
    parser.add_argument('--web-port', type=int, default=5174, help='Port for the website (default 5174).')
    args = parser.parse_args()
    web_port = args.web_port
    if args.guest and args.real_images:
        parser.error('--guest requires mock generation.')
    runtime = args.resume.resolve() if args.resume else RUNTIME_ROOT / ('run-' + str(time.time_ns()))
    if not runtime.resolve().is_relative_to(RUNTIME_ROOT.resolve()) or (args.resume and not runtime.is_dir()):
        raise RuntimeError('Resume must name an existing directory inside backend/backups/free-test-runtime.')
    for port in (9099, 4400, 4500, 8001, web_port):
        if not available(port):
            raise RuntimeError(f'Port {port} is already in use. Stop that demo service before starting another; the real site has not been changed.')
    node = shutil.which('node')
    firebase = shutil.which('firebase.cmd' if os.name == 'nt' else 'firebase')
    python = ROOT / 'backend' / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    vite = ROOT / 'node_modules' / 'vite' / 'bin' / 'vite.js'
    if not node or not python.exists() or not vite.exists():
        raise RuntimeError('Install frontend dependencies and run backend uv sync first.')
    if os.name == 'nt':
        cli = None
        if firebase:
            bin_dir = Path(firebase).parent
            candidates = (bin_dir / 'node_modules/firebase-tools/lib/bin/firebase.js',
                          bin_dir.parent / 'firebase-tools/lib/bin/firebase.js')
            cli = next((candidate for candidate in candidates if candidate.is_file()), None)
        if cli is None:
            raise RuntimeError('Install the official Firebase CLI and add its bin directory to PATH, then retry.')
        auth_command = [node, str(cli)]
    else:
        if not firebase:
            raise RuntimeError('Install the official firebase-tools CLI first.')
        auth_command = [firebase]
    runtime.mkdir(parents=True, exist_ok=True)
    # Use demo-only config, not the repository's real-project Hosting settings.
    config = runtime / 'firebase-demo.json'
    config.write_text(json.dumps({'emulators': {'auth': {'host': '127.0.0.1', 'port': 9099}, 'ui': {'enabled': False}, 'singleProjectMode': True}}), encoding='utf-8')
    common = {**os.environ, 'APP_ENV': 'development', 'PUBLIC_DEMO_MODE': '0', 'FIREBASE_PROJECT_ID': PROJECT,
              'FIREBASE_AUTH_EMULATOR_HOST': '127.0.0.1:9099', 'DATA_BACKEND': 'sqlite',
              'GENERATION_MODE': 'mock', 'PREMIUM_SUBSCRIPTION_MODE': 'mock', 'LOCAL_TEST_GUEST': '1' if args.guest else '0', 'LOCAL_TEST_SAMPLE': '0' if args.real_images else '1', 'JOB_EXECUTOR': 'inline',
              'CELERY_BROKER_URL': '', 'REDIS_CACHE_URL': '',
              'OPENAI_API_KEY': '', 'SUPABASE_URL': '',
              'SUPABASE_SECRET_KEY': '', 'GOOGLE_APPLICATION_CREDENTIALS': '',
              # The WhatsApp bot stays off locally, even with Meta settings in backend/.env.
              'WHATSAPP_APP_SECRET': '', 'WHATSAPP_VERIFY_TOKEN': '', 'WHATSAPP_ACCESS_TOKEN': '', 'WHATSAPP_PHONE_NUMBER_ID': '',
              'ADMIN_UIDS': '', 'PILOT_ALLOWED_UIDS': '', 'DAILY_USER_LIMIT': '0', 'DAILY_GLOBAL_LIMIT': '0',
              'ALLOWED_ORIGINS': f'http://localhost:{web_port},http://127.0.0.1:{web_port}',
              'PUBLIC_WEB_ORIGIN': f'http://localhost:{web_port}', 'PUBLIC_API_ORIGIN': 'http://127.0.0.1:8001'}
    frontend = {**common, 'VITE_API_URL': 'http://127.0.0.1:8001',
                'VITE_SHARED_DEMO': 'false',
                'VITE_LOCAL_TEST_GUEST': 'true' if args.guest else 'false',
                'VITE_LOCAL_AUTO_SIGNIN': 'false' if args.guest or args.sign_in else 'true',
                'VITE_LOCAL_TEST_SAMPLE': 'false' if args.real_images else 'true',
                'VITE_STUDIO_ONLY_PREVIEW': 'true' if args.guest else 'false',
                'VITE_FIREBASE_API_KEY': 'demo-key', 'VITE_FIREBASE_PROJECT_ID': PROJECT,
                'VITE_FIREBASE_AUTH_DOMAIN': PROJECT + '.firebaseapp.com', 'VITE_FIREBASE_APP_ID': 'demo-free-test',
                'VITE_FIREBASE_AUTH_EMULATOR_URL': 'http://127.0.0.1:9099'}
    backend_env = dict(common)
    if args.real_images:
        # Read only the image key, model and quality into memory. Never pass the key to Vite,
        # the emulator, command-line arguments, logs or a new credentials file.
        settings = json.loads(subprocess.check_output([str(python), '-c',
            "import json; from dotenv import dotenv_values; v=dotenv_values('.env'); print(json.dumps({k:v.get(k,'') for k in ('OPENAI_API_KEY','IMAGE_MODEL','IMAGE_QUALITY')}))"],
            cwd=ROOT / 'backend', text=True))
        key = settings.get('OPENAI_API_KEY') or os.getenv('OPENAI_API_KEY', '')
        if not key:
            raise RuntimeError('Configure OPENAI_API_KEY in backend/.env before enabling real images.')
        backend_env.update(GENERATION_MODE='real', OPENAI_API_KEY=key,
                           IMAGE_MODEL=settings.get('IMAGE_MODEL') or 'gpt-image-2.5-sunburst',
                           IMAGE_QUALITY=settings.get('IMAGE_QUALITY') or 'high')
    processes, logs = [], []

    def start(name, command, directory, env):
        log = (runtime / (name + '.log')).open('a', encoding='utf-8')
        logs.append(log)
        process = subprocess.Popen(command, cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        processes.append(process)
        return process

    try:
        auth_args = ['emulators:start', '--only', 'auth', '--project', PROJECT, '--config', str(config)]
        export = runtime / 'auth-export'
        if (export / 'firebase-export-metadata.json').exists():
            auth_args.extend(['--import', str(export)])
        emulator = start('auth', auth_command + auth_args, runtime, common)
        ready('http://127.0.0.1:9099/emulator/v1/projects/' + PROJECT + '/verificationCodes', emulator)
        if not args.guest and not args.sign_in:
            seed_dev_account()
        backend = start('backend', [str(python), '-m', 'uvicorn', 'app.main:app', '--app-dir', str(ROOT / 'backend'), '--host', '127.0.0.1', '--port', '8001'], runtime, backend_env)
        ready('http://127.0.0.1:8001/health', backend)
        web = start('frontend', [node, str(vite), '--mode', 'free-test', '--host', 'localhost', '--port', str(web_port), '--strictPort'], ROOT, frontend)
        ready(f'http://localhost:{web_port}', web)
        print(f'FREE TEST READY: http://localhost:{web_port}/', flush=True)
        print('Open Generate image to start without signing in.' if args.guest
              else 'Sign in using a fictional email or phone.' if args.sign_in
              else f'Signed in automatically as {DEV_EMAIL} (local only). Use --sign-in to see the sign-in screen.', flush=True)
        print('LIVE IMAGE GENERATION: image API calls are billed.' if args.real_images else 'Generation is mock-only; no paid image calls.', flush=True)
        print('Demo data/logs: ' + str(runtime), flush=True)
        print('Keep this process running. Ctrl+C stops only these demo services.', flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(1)
    finally:
        if processes and processes[0].poll() is None:
            # Preserve demo identities alongside SQLite when upgrading/restarting.
            existing_exports = set(runtime.glob('firebase-export-*'))
            with (runtime / 'auth-export.log').open('a', encoding='utf-8') as export_log:
                try:
                    subprocess.run(auth_command + ['emulators:export', str(runtime / 'auth-export'), '--project', PROJECT, '--force'], cwd=runtime, env=common, stdout=export_log, stderr=subprocess.STDOUT, timeout=30, check=True,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                except (subprocess.SubprocessError, OSError):
                    # On Windows the CLI can finish exporting but fail to rename
                    # its staging directory. Copy that complete export instead.
                    preserved = False
                    for candidate in set(runtime.glob('firebase-export-*')) - existing_exports:
                        try:
                            metadata = json.loads((candidate / 'firebase-export-metadata.json').read_text(encoding='utf-8'))
                            auth_path = candidate / metadata['auth']['path']
                            if not auth_path.resolve().is_relative_to(candidate.resolve()):
                                continue
                            json.loads((auth_path / 'accounts.json').read_text(encoding='utf-8'))
                            shutil.copytree(candidate, runtime / 'auth-export', dirs_exist_ok=True)
                            preserved = True
                            break
                        except (OSError, ValueError, KeyError):
                            continue
                    print('Demo accounts saved.' if preserved else 'Demo auth export could not finish; existing local data was retained.', flush=True)
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
        for log in logs:
            log.close()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
