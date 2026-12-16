"""Server-owned credits. SQLite triggers mirror migration 004 in PostgreSQL."""

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS wallets (
    owner_id TEXT PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0 CHECK(balance >= 0)
);
CREATE TABLE IF NOT EXISTS wallet_entries (
    entry_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    amount INTEGER NOT NULL, kind TEXT NOT NULL, job_id TEXT,
    created_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER))
);
CREATE INDEX IF NOT EXISTS wallet_entries_owner ON wallet_entries(owner_id, created_at);
DROP TRIGGER IF EXISTS wallet_welcome;
DROP TRIGGER IF EXISTS wallet_reserve;
CREATE TRIGGER IF NOT EXISTS wallet_reserve BEFORE INSERT ON jobs
WHEN NEW.owner_id IS NOT NULL AND NEW.generation_mode='real'
    AND NEW.status IN ('received','queued','processing') BEGIN
    INSERT OR IGNORE INTO wallets(owner_id,balance) VALUES (NEW.owner_id,0);
    SELECT CASE WHEN (SELECT balance FROM wallets WHERE owner_id=NEW.owner_id)<1
        THEN RAISE(ABORT, 'INSUFFICIENT_CREDITS') END;
    UPDATE wallets SET balance=balance-1 WHERE owner_id=NEW.owner_id;
    INSERT INTO wallet_entries(entry_id,owner_id,amount,kind,job_id)
    VALUES ('job:' || NEW.job_id,NEW.owner_id,-1,'image',NEW.job_id);
END;
CREATE TRIGGER IF NOT EXISTS wallet_mark_reserved AFTER INSERT ON jobs
WHEN NEW.owner_id IS NOT NULL AND NEW.generation_mode='real'
    AND NEW.status IN ('received','queued','processing') BEGIN
    UPDATE jobs SET credit_state='reserved' WHERE job_id=NEW.job_id;
END;
CREATE TRIGGER IF NOT EXISTS wallet_refund AFTER UPDATE OF status ON jobs
WHEN OLD.credit_state='reserved' AND NEW.status IN ('failed','mock_completed') BEGIN
    UPDATE wallets SET balance=balance+1 WHERE owner_id=NEW.owner_id;
    INSERT INTO wallet_entries(entry_id,owner_id,amount,kind,job_id)
    VALUES ('refund:' || NEW.job_id,NEW.owner_id,1,'refund',NEW.job_id);
    UPDATE jobs SET credit_state='refunded' WHERE job_id=NEW.job_id;
END;
CREATE TRIGGER IF NOT EXISTS wallet_spent AFTER UPDATE OF status ON jobs
WHEN OLD.credit_state='reserved' AND NEW.status='completed' BEGIN
    UPDATE jobs SET credit_state='spent' WHERE job_id=NEW.job_id;
END;
"""


WELCOME_CREDITS = 5

EMAIL_WELCOME_CREDITS = 2


def profile_field_checks(name, name_confirmed, city, studio_role, business):
    checks = (bool(name_confirmed and name.strip()), bool(city.strip()), bool(studio_role.strip()))
    return checks if studio_role == 'personal' else (*checks, bool(business.strip()))


def contact_key(value):
    """SHA-256 key for a normalised email address or E.164 phone number."""
    import hashlib
    return hashlib.sha256(value.encode()).hexdigest()


def claim_onboarding_credits(conn, uid, email_key, phone_verified, phone_key=None):
    """Run inside the same write transaction as the wallet ledger updates.

    The first 2 credits come from a new email or a new phone number (WhatsApp), each usable
    once and never both on one account; the profile milestone tops the account up to 5.
    Mirrors catalog_reconcile_contact_credits in Supabase migration 019.
    """
    entries = dict(conn.execute(
        """SELECT kind, SUM(amount) FROM wallet_entries
           WHERE owner_id=? AND kind IN ('welcome','onboarding_email','onboarding_profile','onboarding_phone',
                                        'onboarding_whatsapp','onboarding_email_topup','onboarding_profile_topup',
                                        'onboarding_whatsapp_topup')
           GROUP BY kind""",
        (uid,),
    ))
    own_email = own_phone = False
    if email_key:
        conn.execute('INSERT OR IGNORE INTO onboarding_emails(email_key,owner_id) VALUES (?,?)', (email_key, uid))
        own_email = conn.execute('SELECT owner_id FROM onboarding_emails WHERE email_key=?', (email_key,)).fetchone()[0] == uid
    if phone_key:
        conn.execute('INSERT OR IGNORE INTO onboarding_phones(phone_key,owner_id) VALUES (?,?)', (phone_key, uid))
        own_phone = conn.execute('SELECT owner_id FROM onboarding_phones WHERE phone_key=?', (phone_key,)).fetchone()[0] == uid
    if 'welcome' in entries:
        return {'milestones': dict.fromkeys(('email', 'whatsapp', 'profile', 'phone'), 'legacy'),
                'awarded': 0, 'profile_credits_remaining': 0}

    # Use lifetime welcome awards, including retired phone rewards, even after credits are spent.
    previously_awarded = sum(entries.values())
    profile_earned = 'onboarding_profile' in entries and previously_awarded >= WELCOME_CREDITS
    milestones = {
        'email': 'earned' if own_email else 'already_used' if email_key else 'unavailable',
        'whatsapp': 'earned' if own_phone else 'already_used' if phone_key else 'unavailable',
        'profile': 'earned' if profile_earned else 'pending',
        'phone': 'earned' if 'onboarding_phone' in entries else 'unavailable',
    }
    if not (own_email or own_phone):
        return {'milestones': milestones, 'awarded': 0, 'profile_credits_remaining': 0}

    profile = conn.execute(
        'SELECT name, name_confirmed, city, studio_role, business FROM users WHERE uid=?',
        (uid,),
    ).fetchone()
    targets = [('onboarding_email' if own_email else 'onboarding_whatsapp', EMAIL_WELCOME_CREDITS)]
    if phone_verified and profile and all(profile_field_checks(*profile)):
        milestones['profile'] = 'earned'
        targets.append(('onboarding_profile', WELCOME_CREDITS))

    awarded = 0
    for kind, target in targets:
        amount = target - previously_awarded - awarded
        if amount > 0:
            if kind in entries:
                kind += '_topup'
            conn.execute('INSERT INTO wallet_entries(entry_id,owner_id,amount,kind) VALUES (?,?,?,?)',
                         (f'{kind}:{uid}', uid, amount, kind))
            awarded += amount
    if awarded:
        conn.execute('INSERT INTO wallets(owner_id,balance) VALUES (?,?) '
                     'ON CONFLICT(owner_id) DO UPDATE SET balance=wallets.balance+excluded.balance', (uid, awarded))
    return {'milestones': milestones, 'awarded': awarded,
            'profile_credits_remaining': max(0, WELCOME_CREDITS - previously_awarded - awarded)}

PLANS = [
    {'id': 'starter', 'name': 'Starter', 'original_price': 199, 'price': 99, 'credits': 10},
    {'id': 'seller', 'name': 'Seller', 'original_price': 1999, 'price': 999, 'credits': 120},
    {'id': 'studio', 'name': 'Studio', 'original_price': 19999, 'price': 9999, 'credits': 1300},
]
