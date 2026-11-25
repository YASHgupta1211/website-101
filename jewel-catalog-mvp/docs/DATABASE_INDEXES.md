# Database indexes

SQLite startup creates the indexes after upgrading the schema. Existing records,
anonymous ownership, unique constraints, wallet balances and ledger entries are
preserved. Startup can be rerun; do not recreate or delete the database.

Supabase uses `backend/supabase/migrations/006_query_indexes.sql` after 001-005.
Apply it in the project's SQL Editor. Backend startup does not run cloud DDL.
The migration was tested locally and **has not been applied to live Supabase**.
Existing cloud code continues working before this performance upgrade.

## Query-specific indexes

| Index | Actual query |
| --- | --- |
| `jobs_claim_queue` | Source-ready, undeleted active jobs in submission/ID order; excludes completed history. |
| `jobs_expired_real` | Expired real leases. |
| `jobs_incomplete_upload` | Interrupted uploads. |
| `jobs_owner_submitted` | Owner daily counts and cooldown lookups. |
| `jobs_submitted` | Global daily counts and retention date ranges. |
| `jobs_owner_active` | Owner active-request counts. |
| `jobs_owner_history` | Latest undeleted account history, preserving existing tie ordering. |
| `products_shop_order` | Shop products ordered by creation time and ID. |
| `collections_shop_order` | Shop collections in their existing list order. |
| `shop_customers_shop_order` | Shop customer lists. |
| `callbacks_shop_order` | Shop callback lists. |
| `callbacks_customer_order` | Customer callbacks within a shop and the daily callback limit. |

Primary-key, owner, idempotency and tenant indexes stay intact. Shop URLs already
resolve through the primary key. Category/publication values are currently JSON
text filtered after loading a shop's records; a category index would not help
those queries. This change indexes the shop lookup and ordering they actually use.

SQLite reservation checks now use indexed SQL counts/existence under the same
BEGIN IMMEDIATE transaction instead of loading every job into Python. Disabled
quotas, deleted-job counting, cooldown boundaries, active limits, error precedence,
idempotency and credit behavior are preserved. Supabase already checks in SQL.

The queue predicate now explicitly includes active statuses to match its partial
index. Eligibility is unchanged: delayed requests wait, expired mock attempts can
recover, and potentially billed interrupted real attempts fail for review.
PostgreSQL keeps FOR UPDATE SKIP LOCKED, the same RPC signature and permissions.

## Deployment and inspection

Restart SQLite normally to initialize indexes. SQL 006 is transactional and
rerunnable. Ordinary PostgreSQL index builds block writes while running; apply
this pilot migration in a quiet period. For a large live database, build each
index with CREATE INDEX CONCURRENTLY IF NOT EXISTS as a standalone statement,
verify validity, then apply SQL 006 for its function change. CONCURRENTLY cannot
run inside its BEGIN/COMMIT block. No cloud migration was run automatically.

Use EXPLAIN QUERY PLAN in SQLite and EXPLAIN (ANALYZE, BUFFERS) on representative
read-only SELECTs in PostgreSQL. Refresh planner statistics when assessing real
data. Small tables can correctly use sequential scans. Indexes use storage and
add write work; no specific production latency improvement is claimed.

## Verification on 25 November 2026

All 132 backend tests passed, including six new indexing tests. SQLite checks
trace actual repository queries with representative synthetic data and verify
queue/history/limits/shop index use, ordering without extra sorts, legacy upgrade,
rerunnable initialization and submission-rule parity. A fresh isolated API also
passed startup, /health, public cache/ETag and private-wallet checks.

`backend/tests/check_postgres_indexes.mjs` applied migrations 001-006 in isolated
in-memory PostgreSQL using PGlite. It verified all 12 indexes, reran SQL 006,
preserved a legacy record, checked queue/history query plans, exercised delayed,
duplicate and expired-real claims, and verified RPC permissions. Only Supabase
roles and the storage bucket table are simulated. Hosted Supabase, REST/RLS
integration, multi-process contention and production timings remain external checks.
No customer data, cloud project or paid generation provider was used.

Run ordinary checks from `backend/`:

```sh
uv run python -B -m unittest discover -s tests -v
```

Optional PostgreSQL check from repository root on PowerShell (temporary tool only;
no application dependency or lockfile changes):

```powershell
$indexQaPath = Join-Path $env:TEMP 'jewel-index-postgres'
npm.cmd install --prefix $indexQaPath --no-save --package-lock=false --ignore-scripts @electric-sql/pglite
node jewel-catalog-mvp/backend/tests/check_postgres_indexes.mjs (Join-Path $indexQaPath 'node_modules/@electric-sql/pglite/dist/index.js')
```

References: [SQLite partial indexes](https://www.sqlite.org/partialindex.html),
[PostgreSQL index creation](https://www.postgresql.org/docs/18/sql-createindex.html),
and [PGlite](https://pglite.dev/docs/).
