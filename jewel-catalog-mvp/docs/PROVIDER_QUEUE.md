# Background generation and provider queue

Uploads return HTTP 202 after validation, reservation and durable source storage.
Image generation runs outside the HTTP request through the existing inline worker
or optional Celery workers. The database holds status and credits; disconnecting
the browser does not cancel accepted work. Inline mode needs no Redis.

## Shared admission

Real workers use atomic database admission across API instances and Celery worker
processes sharing the same database. Defaults are:

```dotenv
IMAGE_PROVIDER_CONCURRENCY=1
IMAGE_PROVIDER_INTERVAL_SECONDS=6
```

Concurrency limits active leased real jobs; the interval spaces their admissions.
Admission also covers source retrieval and result persistence, so these defaults
are deliberately conservative. Inline execution remains sequential even if a
higher concurrency is configured; parallel execution uses Celery workers. Tune
settings consistently on all API/worker hosts to the actual provider allowance.
This does not discover the provider's quota or coordinate unrelated applications
using the same provider account. Database time and clock synchronization matter.

Waiting for admission does not claim the job, increment attempts or charge another
credit. Mock work does not consume a provider slot. Existing submission cooldown,
grouped active limits, owner checks and disabled daily quotas remain unchanged.

## Temporary rate limits

An explicit OpenAI temporary 429 (`rate_limit_exceeded`, `slow_down`, or an
uncoded `rate_limit_error`) queues the same output for retry. A valid Retry-After
or retry-after-ms header is honored; otherwise exponential backoff starts at
15 seconds with jitter. There are at most three attempts including the original.
Delays over one hour are terminal rather than retried before the provider allows.
Every confirmed rate rejection also extends a database-wide cooldown, including
the final rejected attempt, to avoid immediately sending other users' requests.

SDK retries remain disabled (`max_retries=0`): the persisted worker owns retries.
Credits stay reserved while waiting. Completion spends the original reservation;
terminal failure refunds once. Timeouts, connection failures, quota/billing
errors, ambiguous 5xx responses and interrupted real attempts are not replayed.
A failure to persist a retry leaves the lease for interrupted-real recovery,
rather than risking a duplicate billable provider call.

Inline polling checks durable work every three seconds. Celery Beat checks it
every 15 seconds and must run exactly once; delayed work is not stored in Celery
countdown tasks. A due time is the earliest eligible time, not a promised start.
Free hosting sleep or worker outages delay processing.

Account status/history and batch endpoints return safe `message` and
`retry_after` fields. No other users' queue details or raw provider diagnostics
are exposed. Studio displays waiting/retry notices and continues polling at a
slower interval after three minutes. Network failures keep the explicit Check
status action; terminal states and unmounted views stop polling.

## Deployment

SQLite initializes its additive dispatch table automatically. Supabase requires
`backend/supabase/migrations/008_provider_queue.sql` after 001-007. Migration 008
adds one private pacing row and service-role-only claim/retry RPCs; it preserves
existing jobs, balances and ledger history. Real cloud startup checks for the new
table and real claims fail closed if the RPC is unavailable. Deploy compatible
API/worker code together, with no old real workers bypassing shared admission.
Keep generation mock until deliberate real activation.

The user confirmed live migrations 006/007 applied on 1 December 2026. Migration
008 was verified locally only and has not been applied to live Supabase by this
change. No runtime secrets, generation mode or hosted services were changed.

## Verification

Observed on 1 December 2026: 171 regression tests passed, followed by all nine
focused provider-queue checks after fractional-clock and zero-interval review.
The isolated PostgreSQL 008 checker, production frontend build, content checker
and whitespace checks passed. API tests confirm health/status remain responsive
while a fake provider waits, against SQLite and simulated Supabase.

`tests/test_provider_queue.py` exercises concurrent claims, persisted pacing,
shared 429 cooldown, retries/refunds, stale leases, Retry-After parsing and
non-replay of timeout/quota failures using temporary SQLite and fake provider
responses. API regressions check owner-only, no-store, sanitized queue status
against SQLite and simulated Supabase.

`tests/check_postgres_provider_queue.mjs <path-to-pglite/dist/index.js>` runs SQL
001-008 and reruns 008 in isolated PostgreSQL, checking actual RPC behavior,
cooldowns, credits, stale tokens, interrupted calls and permissions. It never
connects to Supabase. Real concurrent PostgreSQL connections, deployed Celery
transport and actual provider limits still need hosted verification.

The frontend production build passes. Signed-in desktop/phone screenshots and
interactive flow verification were unavailable because the browser automation
connection could not initialize. No paid provider calls were made.

Provider retry policy follows the [OpenAI rate-limit guidance](https://developers.openai.com/api/docs/guides/rate-limits).
