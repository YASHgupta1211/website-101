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


PLANS = [
    {'id': 'starter', 'name': 'Starter', 'original_price': 199, 'price': 99, 'credits': 10},
    {'id': 'seller', 'name': 'Seller', 'original_price': 1999, 'price': 999, 'credits': 120},
    {'id': 'studio', 'name': 'Studio', 'original_price': 19999, 'price': 9999, 'credits': 1300},
]
