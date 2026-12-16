"""One account per phone number, shared by WhatsApp and the website.

Firebase allows each phone number on one account only, so a seller who first writes on
WhatsApp and later signs in on the website with a phone code lands in the same account.
WhatsApp delivers messages only from the sending number, which is the proof of ownership.
"""
import os
import re

from firebase_admin import auth

from app.auth import AuthUser, firebase_app
from app.wallet import contact_key
from app.whatsapp_store import get_store, whatsapp_enabled

PHONE = re.compile(r'\+[1-9]\d{7,14}')


class AccountUnavailable(RuntimeError):
    pass


def resolve_account(phone):
    """The account that owns this number, created on first contact. Returns the Firebase UID."""
    if not PHONE.fullmatch(phone):
        raise AccountUnavailable('Invalid phone number.')
    app = firebase_app()
    try:
        user = auth.get_user_by_phone_number(phone, app=app)
    except auth.UserNotFoundError:
        try:
            user = auth.create_user(phone_number=phone, app=app)
        except auth.PhoneNumberAlreadyExistsError:
            # Another message from the same number created it first.
            user = auth.get_user_by_phone_number(phone, app=app)
    if user.disabled:
        raise AccountUnavailable('This account is disabled.')
    return user.uid


def whatsapp_account(user: AuthUser):
    """True when this signed-in phone number started on WhatsApp and belongs to this account."""
    if user.demo or user.local_guest or not PHONE.fullmatch(user.phone or ''):
        return False
    # Supabase has the phone-claim table only after SQL 019, which WhatsApp requires.
    if os.getenv('DATA_BACKEND', 'sqlite').strip().lower() != 'sqlite' and not whatsapp_enabled():
        return False
    from app.main import DB_PATH  # The same database the website routes use.
    return get_store(DB_PATH).phone_owner(contact_key(user.phone)) == user.uid
