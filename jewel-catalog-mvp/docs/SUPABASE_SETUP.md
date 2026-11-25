# Supabase PostgreSQL and private image storage

Firebase continues to handle sign-in. FastAPI verifies its tokens and uses a
backend-only Supabase secret for application records and private objects. The
frontend continues to call the existing authenticated API endpoints.

## Create and prepare the cloud project

1. Create a Supabase project and wait for provisioning to finish.
2. Open its SQL Editor and run `backend/supabase/migrations/001_catalog.sql`.
   This creates `public.users`, `public.jobs`, `public.mock_sessions`, indexes,
   and the private `jewel-studio-private` bucket. Then run
   `backend/supabase/migrations/002_launch_controls.sql` for quotas, job leases,
   and deletion metadata. Apply `003_fix_job_clock.sql` as well to repair installations that ran the original
   SQL 002. Apply `004_wallet.sql` and `005_business_suite.sql` for wallet/shop
   features, then `006_query_indexes.sql` for queue, history and scoped query
   indexes. All migrations can be rerun. See [database indexes](DATABASE_INDEXES.md).
3. Obtain the project HTTPS URL and a secret API key from the project settings.
   A legacy `service_role` key is also supported. Add them to `backend/.env`,
   preserving Firebase, OpenAI, and WhatsApp settings.

```dotenv
DATA_BACKEND=sqlite
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SECRET_KEY=your-backend-secret
SUPABASE_STORAGE_BUCKET=jewel-studio-private
```

Keep `DATA_BACKEND=sqlite` until the schema and migration are ready. Never put
the secret in `VITE_` variables, Git, screenshots, or chat. New secret keys are
sent only in the `apikey` header; legacy service-role JWTs also use Authorization.
The SQL uses the default bucket name. For a custom name, update the SQL and env
setting together. Startup refuses a public bucket or incomplete cloud setup.

## Copy existing local data

Stop the backend before copying so no local jobs or profile edits are missed.
Back up `jobs.db`, `uploads/`, and `generated/` together. From `backend/`, run:

```powershell
uv run python -B -m app.migrate_supabase
uv run python -B -m app.migrate_supabase --apply
```

The first command validates files and reports counts without writing cloud data.
The second copies profiles, jobs, mock sessions, originals, completed images,
and available mock prompts. It preserves Firebase UIDs and anonymous records
without assigning owners. Anonymous historical rows with missing files are retained
as metadata only; missing files for account-owned jobs must be restored before
migration can proceed. Pending local jobs become failed in the cloud because
the in-memory queue cannot be transferred. Local records and files are retained.
Reruns skip existing cloud records and preserve their later updates. Uploads use
stable object names, so interrupted copies can be rerun. A failure between object
upload and record creation can leave an unreferenced private object. Retention
cleanup is still needed before a public launch.

Once the copy succeeds, set `DATA_BACKEND=supabase` and restart the backend.
Requests then use Supabase exclusively. Cloud errors return a generic 503 and
never silently write to SQLite. Choosing `sqlite` again accesses the original
local dataset; it does not copy newer cloud data back.

## Access and file handling

All browser access goes through FastAPI. Tables have RLS enabled, grants are
revoked from `anon` and `authenticated`, and no browser storage policies are
created. The backend secret bypasses RLS, so Firebase verification and owner
filters remain mandatory for every public API operation. A separate Supabase
Auth/Firebase third-party integration is unnecessary for this server-only design.

Objects are stored as `<hashed-owner>/<job-or-session-id>/source.png`,
`result.png`, or `prompt.txt`. User IDs are Firebase text IDs, not UUID columns.
Originals and results are fetched through owner-checked API responses with
`private, no-store`. No public image URLs or client-side Supabase secret exist.
Real generation downloads the source into a temporary directory and uploads the
output before marking the job completed. Temporary files are removed afterward.
Mock generation stays enabled and writes only a private prompt object.

## Verify

Run `uv run python -B -m unittest discover -s tests -v`. The suite covers local
SQLite and simulated Supabase HTTP/storage behavior, ownership, errors, and a
rerunnable migration without real cloud writes or paid generation calls.

After connecting a real project, verify profile save/reload, photo submission,
mock completion, source retrieval, and account history. Sign in with a second
account and verify it cannot access the first account's job or source. Real cloud
credentials, bucket rules, and live provider behavior require a live check.

SQL 002 persists job claims and recovers expired mock leases. Interrupted real
provider attempts fail for operator review to avoid duplicate billing. Plan
storage/bandwidth quotas, retention, and database backups for your launch.

Bulk uploads require `007_bulk_generation.sql` after 001-006. See [bulk generation](BULK_GENERATION.md).
