"""Firebase identity verification for all user-owned API resources."""
import os
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import firebase_admin
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth, credentials
from google.auth.credentials import AnonymousCredentials

load_dotenv(Path(__file__).resolve().parents[1] / '.env')
bearer = HTTPBearer(auto_error=False)


class EmulatorCredentials(credentials.Base):
    """Demo-only auth verification never loads production Admin credentials."""
    def get_credential(self):
        return AnonymousCredentials()


@dataclass(frozen=True)
class AuthUser:
    uid: str
    email: str = ''
    name: str = ''
    phone: str = ''
    email_verified: bool = False
    providers: tuple[str, ...] = ()
    demo: bool = False
    local_guest: bool = False


@lru_cache(maxsize=1)
def firebase_app():
    project_id = os.getenv('FIREBASE_PROJECT_ID', '').strip()
    if not project_id:
        raise HTTPException(status_code=503, detail='Account sign-in is not configured yet.')
    if os.getenv('APP_ENV') == 'production' and os.getenv('FIREBASE_AUTH_EMULATOR_HOST'):
        raise HTTPException(status_code=503, detail='Authentication configuration is invalid.')
    emulator = bool(os.getenv('FIREBASE_AUTH_EMULATOR_HOST'))
    if emulator and not project_id.startswith('demo-'):
        raise HTTPException(status_code=503, detail='Use a demo project for local authentication tests.')
    try:
        return firebase_admin.get_app('jewel-studio')
    except ValueError:
        try:
            return firebase_admin.initialize_app(
                EmulatorCredentials() if emulator else credentials.ApplicationDefault(), {'projectId': project_id},
                name='jewel-studio',
            )
        except Exception:
            raise HTTPException(status_code=503, detail='Account verification is temporarily unavailable.')


def require_user(token: HTTPAuthorizationCredentials | None = Depends(bearer)) -> AuthUser:
    if token is None or token.scheme.lower() != 'bearer':
        raise HTTPException(status_code=401, detail='Sign in to continue.', headers={'WWW-Authenticate': 'Bearer'})
    app = firebase_app()
    try:
        claims = auth.verify_id_token(
            token.credentials, app=app, check_revoked=True, clock_skew_seconds=30,
        )
    except (auth.InvalidIdTokenError, auth.RevokedIdTokenError, auth.UserDisabledError, ValueError):
        raise HTTPException(status_code=401, detail='Your session has expired. Sign in again.', headers={'WWW-Authenticate': 'Bearer'})
    except Exception:
        raise HTTPException(status_code=503, detail='Account verification is temporarily unavailable.')
    uid = claims.get('uid')
    if not isinstance(uid, str) or not uid:
        raise HTTPException(status_code=401, detail='Invalid account session.')
    from app.shared_demo import demo_enabled
    demo = demo_enabled()
    if demo:
        if (claims.get('demo_scope') != os.getenv('PUBLIC_DEMO_SCOPE')
                or not uid.startswith('demo-preview-')
                or not isinstance(claims.get('demo_until'), (int, float))
                or claims['demo_until'] <= time.time()):
            raise HTTPException(401, 'This demo session has ended. Open Try demo for a new workspace.')
    elif claims.get('demo_scope'):
        raise HTTPException(401, 'Demo sessions cannot access real accounts.')
    local_guest = (
        os.getenv('LOCAL_TEST_GUEST') == '1'
        and local_mock_preview()
        and (claims.get('firebase') or {}).get('sign_in_provider') == 'anonymous'
    )
    return AuthUser(
        uid=uid, email=claims.get('email') or '', name=claims.get('name') or '',
        phone=claims.get('phone_number') or '',
        email_verified=claims.get('email_verified') is True,
        providers=tuple((claims.get('firebase') or {}).get('identities', {}).keys()),
        demo=demo, local_guest=local_guest,
    )


def local_mock_preview():
    return (
        os.getenv('APP_ENV') == 'development'
        and os.getenv('FIREBASE_PROJECT_ID') == 'demo-jewel-free-test'
        and os.getenv('FIREBASE_AUTH_EMULATOR_HOST') == '127.0.0.1:9099'
        and os.getenv('DATA_BACKEND') == 'sqlite'
        and os.getenv('GENERATION_MODE') == 'mock'
    )


def require_verified_user(user: AuthUser = Depends(require_user)) -> AuthUser:
    if user.demo or user.local_guest:
        return user
    if not user.email_verified and not user.phone:
        raise HTTPException(status_code=403, detail='Verify your email address before using the studio.')
    return user
