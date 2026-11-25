# Bulk photos and multiple image types

Generate image (`/studio`) now opens **Bulk & multiple styles**. The existing
Single image workflow remains available. Select one photo or multiple photos,
then save guided answers for each photo before reviewing the complete request.
Nothing is submitted until Confirm & request is pressed.

For each source photo choose any combination of:

- Product photo: a standard view of the complete piece.
- Close-up: product-only macro detail, with fidelity requirements.
- Female model: an adult female model wearing the piece.
- Male model: an adult male model wearing the piece.

Every selected type has independent age, skin tone, outfit, intended use and
optional wishes. Age/skin/outfit stay visible but disabled for product/close-up
outputs; hidden model answers are omitted from those requests. Choices for one
photo never overwrite the next photo. Vendors can remove photos or edit answers
before confirmation. Review shows the selected types and total output count.
Each output appears separately for comparison, PNG download and Add to my shop
app when truly completed. Mock/unfinished outputs remain ineligible.

## Limits and credits

Up to 10 source photos, 10 MB each and 50 MB total; JPEG, PNG and WebP. Every file
uses the existing 25-megapixel validation/PNG normalization. Normalized batch
content is bounded to 100 MB. CPU-heavy normalization runs off the API event
loop so polling and health requests remain responsive. Each photo permits four unique output types,
therefore at most 40 outputs per batch.

A real output reserves one credit. The entire batch reservation is atomic: if
funds or quota are insufficient, no output rows or debit entries are committed.
Failures/mock completion refund each reserved credit once; successful completion
spends it as before. Ordinary mock batches are free and produce prompt files,
not images. Checkout remains disabled. The browser sends its known generation
mode with confirmation; a changed server mode rejects the request before creating
jobs, requiring the vendor to review the price again.

Daily quotas, when enabled, count outputs. Cooldown is checked once per new
batch; the existing active limit counts a batch as one logical request. Each
ungrouped single job also counts as one request. This allows a batch under the
default active limit of one while blocking a second batch/single request until
the current group finishes. Worker concurrency is independent and unchanged.

## API, persistence and recovery

- POST `/batches`: authenticated owner multipart `images` (repeated), JSON `brief`,
  optional `expected_mode`, and required Idempotency-Key (16-96 safe characters).
- GET `/batches/{id}`: verified owner-only status/preferences for up to 40 child
  jobs, plus `upload_complete`. Other users receive 404.
- DELETE `/batches/{id}`: cancel only an incomplete upload before source activation;
  credit refunds are idempotent. Queued/processing/completed batches cannot use
  this cancellation path. Ordinary terminal job deletion remains unchanged.

Example brief for two uploads:

```json
{"photos":[
  {"outputs":[
    {"model_type":"Product only","use_case":"Product catalog"},
    {"model_type":"Product only","shot_type":"Close-up","use_case":"Instagram post"},
    {"model_type":"Female","age_range":"35-40","skin_tone":"Deep","outfit":"Modern","use_case":"Product catalog"}
  ]},
  {"outputs":[{"model_type":"Male","outfit":"Traditional","use_case":"WhatsApp sharing"}]}
]}
```

Each output is a normal durable job carrying `batch_id`. The API validates every
file/brief, reserves all rows/credits in one transaction, writes one normalized
private source per photo shared by its variants, then atomically activates the
batch after every source is durable. Retrying the same owner/key/brief returns
the same rows without another debit; changed input conflicts. Local source
writes use atomic replacement so overlapping safe retries cannot expose a
partially written PNG. A failed source upload leaves all child jobs unclaimable.
A same-key retry can repair it; an incomplete cancellation refunds without starting
a provider call. Uploads abandoned for the existing timeout fail safely.

After activation the existing inline/Celery worker processes persisted child
jobs. Closing the tab does not stop them. Interrupted real attempts retain the
existing no-automatic-replay policy. Broker outages remain recoverable from the
DB. Group tracking is restored from the account's latest 12 job references;
the group status endpoint contains every remaining output even beyond those 12.
Transient status failures offer a recheck. Ambiguous uploads freeze editing and
retain the same reference for retry; they never create a new batch automatically.
If the tab lost the source files before activation, cancel the incomplete upload
and select them again. No private draft/account data is added to localStorage.

All batch APIs are private/no-store. Tracking IDs are references, not authorization.
Existing source/result owner checks, terminal deletion, retention and separate
published catalog objects are retained. No result is published automatically.

## Deployment

SQLite startup adds `jobs.batch_id` and the owner/batch lookup index automatically,
without rewriting existing rows. For Supabase, apply
`backend/supabase/migrations/007_bulk_generation.sql` after 001-006. It adds the
column/index, atomic reservation/activation/cancellation RPCs and grouped active
counting for single reservations. RPCs remain service-role-only, with the same
reservation lock and credit triggers. The migration has been validated locally;
it has **not been applied to live Supabase**.

Restart/deploy API and any Celery workers together so workers load the close-up
prompt behavior. Beat remains required in Celery mode. The example Nginx proxy
allows a 51 MB request body specifically for POST `/batches`; other private paths
stay uncached. Hosted proxies must permit this upload size too. Real generation
remains an explicit external activation; this change keeps mock mode.

## Verification on 25 November 2026

All 151 backend tests and the production build passed. Checks cover two
photos/four output types, per-output preference persistence,
shared originals, owner isolation, retries and mismatched keys, malformed images/
briefs, hidden model answers, grouped active limits, full batch daily counts,
storage interruption and repair, incomplete cancellation, atomic credit rollback,
per-output refunds, and stale generation-mode quotes. Existing single-image,
security, worker, catalog and indexing checks are retained.

`tests/check_postgres_batches.mjs` ran SQL 001-007 in isolated PostgreSQL through
PGlite and reran 007. It verified atomic credits/rollback, idempotency, grouped
limits, source activation, cancellation, refunds and service-role RPC permissions.
No live Supabase or paid provider was contacted. Use the temporary PGlite setup in
[database indexing](DATABASE_INDEXES.md), replacing the checker filename with
`check_postgres_batches.mjs`.

Edge browser QA on the local Auth emulator verified two source photos, independent
styles/answers, the four-output review, mock completion, result selection,
reload restoration, phone width, and the retained single-image form without
runtime errors. Desktop/phone screenshots were captured locally. Synthetic mock
requests were removed after verification. Existing demo identities and data were
preserved across the development restart. Real image quality/provider billing,
hosted upload limits and Supabase deployment remain external checks.
