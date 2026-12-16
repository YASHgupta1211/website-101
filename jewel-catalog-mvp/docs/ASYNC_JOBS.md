# Redis, Celery and job processing

Image generation and hourly private-file cleanup can run outside the API using Celery and
Redis. The existing database remains the source of job status, ownership, credits,
leases and pending work. Celery messages contain a job reference only. There is no
Celery result backend and no image, token or preference payload in the broker.

## Modes

Real image calls additionally use database-wide concurrency/pacing and bounded
retries for explicit temporary 429 rejections. See [provider queue](PROVIDER_QUEUE.md)
for migration 008, defaults and retry/credit behavior. Mock mode remains default.

- `JOB_EXECUTOR=inline` (default): the existing in-process durable worker and
  cleanup loop. This keeps `npm run dev:free` independent of Redis/Docker.
- `JOB_EXECUTOR=celery`: the API persists/activates the source, sends a notification,
  and returns 202. Separate Celery workers perform generation. Run exactly one
  Beat scheduler for recovery and private-file cleanup. The API starts neither worker loop.

A broker outage after persistence does not reject an accepted request. Its row
remains pending, with any real credit reservation intact. After broker recovery,
Beat runs a bounded sweep every 15 seconds. It also finds mock attempts with
expired leases and respects the database retry delay. HTTP status/history still
comes from the account-scoped database, never from a Celery task ID.

Late acknowledgements and worker-loss redelivery can produce duplicate messages.
Existing atomic database claims and heartbeat leases prevent concurrent execution.
Completed attempts are not replayed. An interrupted real attempt is failed for
review after lease expiry; it is never automatically resubmitted to a paid API.
Mock storage failures retain bounded retries. Generation remains mock by default.

## Optional local Docker stack

Docker Desktop with Linux containers is required on Windows; Celery does not
support native Windows workers. From the repository root, after configuring the
existing `jewel-catalog-mvp/backend/.env`:

```sh
docker compose up --build
```

This starts:

| Service | Purpose |
| --- | --- |
| API | `http://127.0.0.1:8002`, health at `/health` |
| Worker | Two Linux Celery worker processes |
| Beat | One recovery and private-file cleanup scheduler |
| Broker Redis | AOF persistence, no eviction; no public port |
| Cache Redis | Separate expendable 64 MB LRU cache; no public port |
| Edge proxy | `http://127.0.0.1:8003`, allowlisted public HTTP cache |

The stack deliberately uses mock generation and its own shared SQLite/files
volume, preserving existing application/demo files. A small init service sets
ownership of that new volume for the non-root application user. All backend
processes use the same working directory and files. Stop with `docker compose
stop`; preserve volumes when restarting. `down --volumes` would delete this
stack's data and should not be used to restart it.

Point the normal frontend's `VITE_API_URL` at `http://127.0.0.1:8003` and restart
Vite to exercise the edge layer. Keep the existing free launcher on 5174/8001
separate. Do not edit its isolated environment to connect it to this stack.
Firebase still needs valid project settings and usable credentials inside the API
container. Host filesystem credential paths do not become container paths: mount
the existing external service-account file read-only via a local Compose override
or use suitable workload credentials. Never copy it into the image/repository.
Real Firebase provider delivery and externally configured services remain separate.

## Other Linux deployments

Install with `uv sync` and provide the same data/storage and generation settings
to API, worker and Beat, including:

```dotenv
JOB_EXECUTOR=celery
CELERY_BROKER_URL=rediss://user:password@your-broker:6379/0
REDIS_CACHE_URL=rediss://user:password@your-separate-cache:6379/0
GENERATION_MODE=mock
```

Run from `jewel-catalog-mvp/backend/` in separate supervised processes:

```sh
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
uv run celery -A app.celery_app:celery_app worker --loglevel=WARNING --concurrency=2
uv run celery -A app.celery_app:celery_app beat --loglevel=WARNING --schedule=/writable-volume/celerybeat-schedule
```

For separate hosts use the configured Supabase backend/private bucket and existing
SQL migrations. Do not use independent SQLite databases or local image folders.
Redis is not a replacement for Supabase. Use a private network, authentication and
verified TLS for hosted Redis; `rediss` requires certificate verification. Broker
and evicting cache must be separate instances, not merely different logical DBs.
A full broker refuses notifications rather than evicting accepted tasks. Recover
from the durable job table after restoring it. Keep Beat singular and monitor
worker availability, broker memory and queue age. `/health` is API liveness only;
it does not prove workers/broker/CDN are available.

The existing `render.yaml` stays on the free inline preview configuration. It does
not provision paid workers, Redis or a CDN. Queue deployment requires those
services and runtime environment settings; no external services were created.

## Checks and limits

Run `uv run python -B -m unittest discover -s tests -v`. Queue checks use temporary
SQLite, mock generation, fake broker failures and a real Celery consumer with
in-memory transport. They cover duplicate delivery, delayed recovery, interrupted
real attempts, JSON-only messages, no result store, TLS settings and API/worker
separation. They make no paid provider calls.

Docker/Redis binaries are unavailable in this workspace. The full Docker stack,
real Redis transport, Nginx hits and hosted service/provider delivery need runtime
verification. Inspect `X-Cache-Status` through port 8003, test broker/worker
restarts, and submit an authenticated mock request before using this setup live.

Implementation references: [Celery Redis broker](https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html),
[Celery acknowledgements and configuration](https://docs.celeryq.dev/en/stable/userguide/configuration.html),
and [Celery Windows support](https://docs.celeryq.dev/en/stable/faq.html#does-celery-support-windows).

Observed on 25 November 2026: all 126 backend tests, frontend production build
and content checks passed. A fresh isolated Celery-mode API passed /health, public
cache/ETag and private-wallet checks. No live image call or user-data migration
was performed. Real Redis, Docker/Nginx and hosted CDN checks remain unverified.
