# Architecture

This document describes system design. Use [AGENTS.md](AGENTS.md) for development
rules and [CONTEXT.md](CONTEXT.md) for implementation status and next steps.
Application paths below are relative to `jewel-catalog-mvp/`.

## Technology Stack

| Layer | Implementation |
| --- | --- |
| Website | React 19, TypeScript, Vite 6; shared CSS |
| Identity | Firebase Authentication; backend Firebase Admin token verification |
| API | Python 3.12+, FastAPI, Pydantic, Uvicorn; dependencies managed with uv |
| Data | SQLite locally or backend-only Supabase REST and private object storage |
| Images | Pillow validation/PNG normalization; OpenAI image edits with a configurable model |
| Jobs | Database-backed claims/leases; inline worker by default; optional Celery/Redis |
| Hosting configuration | Firebase Hosting frontend; Render Docker API; optional Linux Compose stack |

## Website and Identity Boundaries

`src/main.tsx` loads the authenticated application separately from marketing
content and the independent `/error` recovery page. `/about/` and `/learn/` pages
are prerendered during the build and hydrated by the same React components.

`AuthContext.tsx` owns session/account state; `api.ts` attaches refreshed Firebase
bearer tokens. FastAPI verifies identity and ownership before accessing private
records. Firebase handles authentication; Supabase stores application data and
files. Supabase secrets never enter browser code.

`/studio` supports single and bulk generation. Business routes manage the shop,
catalog and customer leads. `/business/preview` renders an authenticated owner
preview, including drafts. Public `/shop/{slug}/` serves published products and
shop details; customers browse without signing in. Verified phone and consent
gate favourites and callback requests. Admin access uses a backend UID allowlist.

## Generation Pipeline

1. The seller uploads photos, answers guided questions and confirms output count
   and credit cost.
2. `main.py` or `routers/batches.py` validates input and reserves jobs/credits
   atomically through `persistence.py` or `supabase_backend.py`.
3. Normalized private sources become durable before jobs are activated. Batch
   variants share their source image.
4. `job_dispatch.py` notifies the inline worker or Celery. The database remains
   authoritative even if notifications fail.
5. `worker.py` claims work, renews leases, builds the prompt and invokes the image
   service. Completion or failure settles the reserved credit exactly once.
6. Account-scoped polling retrieves status; completed results support download
   and deliberate catalog publication. Catalog assets are separate private copies.

Mock mode produces prompt files rather than images. Interrupted potentially
billed attempts fail for review instead of automatic replay. Celery mode requires
separate Linux workers and exactly one Beat scheduler; its broker carries job
references only. Broker Redis and expendable cache Redis are separate instances.

## Storage, Caching and Customer App

Repositories enforce owner/shop scope. SQL migrations extend Supabase; SQLite
initialization performs additive upgrades. Private originals, results, accounts,
wallets, leads and owner previews are no-store. Authenticated image fetches use
temporary, revoked blob URLs.

Published catalog JSON/images may remain stale for at most 30 seconds across
origin, browser and edge caches. Optional Redis revisions coordinate mutation
invalidation. Plans have a separate 60-second cache. The shop service worker caches
only shell assets, not customer records or catalog responses.

Each shop has a scoped PWA manifest and install instructions. Customer sharing
requires published content, real authentication and public HTTPS web/API origins.
Hosting files are deployment configuration, not proof of a live deployment.

The optional temporary shared demo uses the same real Firebase token verifier
with signed, expiring demo claims and a per-run scope. Its data/files stay in a
dedicated ignored SQLite directory, not Supabase. Normal APIs reject demo tokens;
the demo rejects ordinary accounts. Each visitor gets a separate sample shop.
Mock uploads remain prompt-only; an explicitly imported sample result lets users
test catalog operations. No Google/phone linking, SMS, admin access or paid image
key is available in this mode. See `docs/TEMPORARY_SHARING.md`.

## Detailed References

See `docs/BULK_GENERATION.md`, `docs/BUSINESS_SUITE.md`, `docs/CACHING.md`,
`docs/ASYNC_JOBS.md`, `docs/DATABASE_INDEXES.md` and `docs/PUBLIC_SHOP_SETUP.md`.
