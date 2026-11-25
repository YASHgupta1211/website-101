"""Additive SQLite indexes for the queries used by the application.

Cloud equivalents live in supabase/migrations/006_query_indexes.sql.
Create these only after the startup column migrations have finished.
"""

JOB_INDEXES = (
    "CREATE INDEX IF NOT EXISTS jobs_owner_batch ON jobs(owner_id, batch_id, created_at, job_id) WHERE batch_id IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS jobs_claim_queue ON jobs(submitted_at, job_id) "
    "WHERE deleted_at=0 AND source_ready=1 AND status IN ('received','queued','processing')",
    "CREATE INDEX IF NOT EXISTS jobs_expired_real ON jobs(lease_until) "
    "WHERE status='processing' AND generation_mode='real'",
    "CREATE INDEX IF NOT EXISTS jobs_incomplete_upload ON jobs(submitted_at) "
    "WHERE status IN ('received','queued') AND source_ready=0",
    "CREATE INDEX IF NOT EXISTS jobs_owner_submitted ON jobs(owner_id, submitted_at)",
    "CREATE INDEX IF NOT EXISTS jobs_submitted ON jobs(submitted_at)",
    "CREATE INDEX IF NOT EXISTS jobs_owner_active ON jobs(owner_id) "
    "WHERE status IN ('received','queued','processing')",
    "CREATE INDEX IF NOT EXISTS jobs_owner_history ON jobs(owner_id, created_at) WHERE deleted_at=0",
)

SHOP_LIST_TABLES = ('products', 'collections', 'shop_customers', 'callbacks')


def initialize_job_indexes(connection):
    for statement in JOB_INDEXES:
        connection.execute(statement)


def initialize_suite_indexes(connection):
    for table in SHOP_LIST_TABLES:
        connection.execute(f'CREATE INDEX IF NOT EXISTS {table}_shop_order ON {table}(shop_id, created_at, id)')
    connection.execute('CREATE INDEX IF NOT EXISTS callbacks_customer_order ON callbacks(shop_id, owner_id, created_at, id)')
