# Agent Reference (full rules and feature history)

Moved verbatim from AGENTS.md on 11 December 2026 to keep the always-loaded AGENTS.md short. Nothing was removed. Some values below are older than the code (for example welcome credits, upload limits, the bulk form and test counts); AGENTS.md "Current behavior" lists the verified values.

---

# Repository Guidelines

## Product & Current State

Jewel Studio turns a seller's jewelry photo and guided preferences into a catalog image. The intended channels are the website and WhatsApp. The current focus is a low-budget invited pilot supporting product-only images and female/male adult models, with jewelry accuracy as the priority.

The website supports Firebase Google, passwordless email-link, and phone-code signup/sign-in, guided styling questions, confirmation, tracking, original/result comparison, and PNG download when a real result exists. Firebase must be configured before live sign-in works; missing configuration fails closed. Profiles and the latest 12 job references are loaded from the backend for the current UID. Browser-local profiles/history are no longer treated as account identity or imported into an account. Legacy anonymous database records are retained with no assigned owner.

Generation defaults to `GENERATION_MODE=mock`; the worker exposes `MOCK_GENERATION` for compatibility and tests. Mock jobs write a prompt text file and finish as `mock_completed`; they do not produce an image. Keep this status distinct from `completed` in the UI. Live WhatsApp webhook verification and signature checks exist, but incoming conversation handling, media download, and result delivery are not implemented. The guided WhatsApp flow is available through authenticated mock endpoints only; these are disabled with `APP_ENV=production`.

The app routes are `/` (public landing page), `/signin` (signup/sign-in and email-link completion), and `/studio` (authenticated dashboard). Do not replace the landing page with the dashboard or bypass the studio gate. First-time and returning users share the same provider flows; email uses passwordless links, not passwords. Firebase project creation, provider activation, authorized domains, and credentials remain external setup steps.

## Project Structure & Module Organization

The application lives in `jewel-catalog-mvp/`.

- `src/App.tsx` contains the guided upload flow, polling, private image fetches, and account-owned history. `src/AuthContext.tsx`, `src/AuthPage.tsx`, and `src/firebase.ts` provide Firebase session and signup flows; `src/api.ts` attaches refreshed bearer tokens. `src/SiteChrome.tsx` handles the account profile. `src/main.tsx` mounts the app.
- `src/styles.css` defines the responsive luxury-studio design: ivory, olive, restrained gold, serif headings, and accessible focus states. Preserve this visual direction when extending the interface.
- The signed-in account profile opens in the native `<dialog>` anchored below the profile icon at the right edge. `SiteChrome.tsx` measures the trigger and updates panel position on resize and scroll; keep the account-specific positioning scoped to `.account-profile-dialog`, preserving centered positioning for other dialogs, viewport bounds, backdrop dismissal, Escape handling and focus restoration.
- `public/images/studio-editorial.png` is decorative AI-generated hero artwork. Its provenance and prompt are in `public/images/README.md`. It is an editorial concept, not a customer result or evidence of product accuracy.
- `backend/app/auth.py` verifies Firebase ID tokens (including revocation/disabled-user checks) and enforces verified email or phone ownership. `docs/AUTH_AND_DEPLOYMENT.md` describes setup and public-launch prerequisites.
- `backend/app/main.py` defines FastAPI startup, upload validation, and job/status/source/result endpoints. `persistence.py` selects SQLite or Supabase repositories; `supabase_backend.py` provides backend-only REST and private object storage. `app/migrate_supabase.py` copies local data without deleting it. `docs/SUPABASE_SETUP.md` and `backend/supabase/migrations/001_catalog.sql` describe cloud setup.
- `backend/app/services/preferences.py` validates website catalog preferences. `prompt_builder.py` builds one brief in priority order (exact product, customer choices, then per-job art direction seeded by the job ID, model rules for worn shots, finish); see `docs/IMAGE_PROMPT.md`. `image_generation.py` calls the image-edit API.
- `backend/app/worker.py` processes persisted jobs with atomic claims, expiring leases, and heartbeat renewal; inline polling is the default, with optional Redis/Celery execution via `celery_app.py`. `job_queue` is only a wake-up hint. `job_policy.py` defines quotas and deployment validation; `maintenance.py` handles deletion/retention. `backend/app/routers/whatsapp.py` handles webhook security and account-owned mock conversations.
- `backend/tests/test_catalog_flow.py` contains automated API/worker tests. `backend/test_pipeline.html` is a legacy manual browser harness without bearer-token support; use authenticated `/docs` or tests for the current API; repository-root `images.jpg` is an existing image asset.
- Frontend/backend `.env.example` files document configuration. `firebase.json` provides SPA hosting rewrites and a local Auth emulator; it does not represent an active deployment.
- Runtime data includes `backend/jobs.db`, `backend/uploads/`, and `backend/generated/`. Build output is `dist/`; dependencies and TypeScript build caches are under `node_modules/`.

## Build, Test, and Development Commands

Use Node.js 20.19+ or 22.12+, npm, Python 3.12+, and uv.

Run frontend commands from `jewel-catalog-mvp/`:

- `npm ci` installs dependencies from the lockfile.
- `npm run dev` starts Vite, normally on port 5173.
- `npm run build` runs TypeScript checks and creates the production bundle.
- `npm run preview` serves the production build locally. The backend must also run for API features.

On Windows PowerShell, use `npm.cmd` if script execution policy blocks `npm.ps1`.

Run backend commands from `jewel-catalog-mvp/backend/`:

- `uv sync` installs Python dependencies.
- `uv run uvicorn app.main:app --reload` starts FastAPI on port 8000 and its in-process worker. Keep this working directory because storage paths are relative.
- `uv run python -B -m unittest discover -s tests -v` runs isolated backend tests without real provider calls.

The frontend uses `VITE_API_URL` (default `http://127.0.0.1:8000`); backend `ALLOWED_ORIGINS` defaults to localhost and 127.0.0.1 on port 5173. Keep these aligned when changing development addresses. API documentation is at `/docs`, and `/health` reports basic availability.

## API & Data Conventions

- Job endpoints require a Firebase bearer token and verified email or phone ownership. Every job query, original, and result must enforce `owner_id`; return 404 for other users' jobs. `GET /me` and `PUT /me` expose/update the authenticated profile; name and business are editable, while email and phone come from Firebase claims. Never infer identity from a client-supplied UID, email, job ID, or localStorage.
- `GET /jobs` lists account-owned history. Never put ID tokens in image URLs: fetch authenticated image blobs and revoke object URLs when the view unmounts. Use private/no-store responses for account resources.
- `POST /jobs` accepts multipart `image` and optional JSON-encoded `preferences`. The supported model types are `Product only`, `Female`, and `Male`. Model requests include adult age range, skin tone, and outfit; product-only requests discard hidden model answers.
- Legacy `style=ivory|sand|midnight` uploads remain supported when preferences are absent. Explicit preferences supply the generation settings; style values are still validated if supplied.
- Upload validation limits files to 10 MB and 25 megapixels and normalizes accepted images to PNG. The website accepts JPEG, PNG, and WebP.
- `GET /jobs/{job_id}` reports status; `/jobs/{job_id}/source` serves the normalized original; `/jobs/{job_id}/result` serves PNG output only for `completed` jobs.
- Persist preferences in `jobs.preferences_json`. Startup creates this column for new databases and adds it to older tables with an empty-object default, preserving existing records. Startup also adds owner, original-filename, and creation-time columns plus a users table. This does not reconstruct preferences or assign account ownership to older anonymous jobs.
- Current worker states are `received`, `processing`, `completed`, `failed`, and `mock_completed`; the frontend also recognizes `queued`. Polling must stop for terminal states and cancel obsolete requests when changing the selected job or unmounting.
- Close SQLite connections explicitly and preserve transaction handling. Keep generation behavior in services and worker orchestration separate from HTTP handlers.

## Coding Style & Naming Conventions

Match surrounding code. TypeScript uses two-space indentation, single quotes, and omitted statement semicolons. Use PascalCase for React components and types, camelCase for functions and variables, and uppercase snake_case for constants. Python uses four-space indentation and snake_case functions and modules.

TypeScript enables strict and unused-code checks. There is no configured formatter or linter. Keep form controls labeled, choices keyboard-accessible, layouts usable at phone widths, and animations compatible with reduced-motion preferences. Preserve confirmation before generation and customer-friendly recovery actions.

## Testing Guidelines

Backend tests use Python's standard-library unittest with httpx ASGI requests, temporary storage, and fake provider output. They cover upload validation, preference persistence and rejection, product/model prompts, terminal mock and failure states, original/result retrieval, and the WhatsApp mock conversation. Do not use development data or paid provider calls in routine tests. Security tests cover missing/invalid/revoked tokens, unverified email, owner isolation, profile separation, and legacy migration. Firebase Authentication emulation uses a demo project without real SMS or email; never enable emulator settings on production. The current suite contains 151 backend tests across SQLite and simulated Supabase, including cloud failure, migration, business-suite, caching and customer storefront checks. There is no automated frontend test framework or coverage threshold. Prior browser checks used the official Auth emulator for Google, email-link, and phone signup without real messages; production provider delivery still needs verification.

For frontend changes, run `npm run build`. For backend changes, run the relevant unittest checks and verify `/health`. For flow changes, manually exercise upload, all presentation modes, conditional questions, review/edit/confirm, mock completion, and failure recovery. Check refresh/history restoration, original/result comparison, polling cancellation, and desktop/phone layouts. Verify unavailable services offer a status recheck instead of encouraging duplicate submissions. Include screenshots for UI changes and record observed verification results and limitations in the PR.

## Documentation Maintenance

Keep root `README.md` as the project overview and quick start, `jewel-catalog-mvp/README.md` as application notes, and `docs/AUTH_AND_DEPLOYMENT.md` as the detailed Firebase and launch guide. Keep the distinction between implemented code, emulator verification, externally configured services, and production readiness explicit. Preserve mock generation unless real generation is deliberately requested.

## Commit & Pull Request Guidelines

History uses short, descriptive messages such as `Add WhatsApp integration groundwork`. Follow that style and keep commits focused. PRs should describe the problem and resulting behavior, link relevant issues, list verification steps, and include screenshots for UI changes.

## Supabase Data Backend

`DATA_BACKEND=sqlite` is the default. Switching to `supabase` requires `SUPABASE_URL`,
`SUPABASE_SECRET_KEY`, and a private `SUPABASE_STORAGE_BUCKET` (default
`jewel-studio-private`). Run the SQL and copy data before switching. Cloud setup
and live verification are external steps. Never silently fall back to SQLite on
cloud failure. Firebase sign-in remains unchanged; the backend secret accesses
Supabase after owner checks. RLS is enabled and browser-role table grants revoked.
Keep the secret out of frontend code and logs. Real generation uses temporary
local files and uploads results before marking completion. Mock mode persists a
private prompt object. Migration preserves UIDs and anonymous records, skips
existing cloud records on rerun, and marks old pending jobs failed. It preserves
all local files. Run SQL migrations 002 and 003 before the launch-control code. Migration 003 repairs a reserved clock-variable name in the original SQL 002. Jobs persist across restarts with atomic claims; interrupted real-provider attempts fail instead of being automatically replayed.

## Security, Configuration & Deployment Limits

Keep API keys in `backend/.env`. Image generation uses `OPENAI_API_KEY`; WhatsApp verification uses `WHATSAPP_VERIFY_TOKEN` and `WHATSAPP_APP_SECRET`. Keep secrets out of frontend code, `VITE_` variables, and logs. Firebase web app identifiers in `VITE_FIREBASE_*` are public configuration, not Admin credentials. Keep service-account JSON outside the repository and use `GOOGLE_APPLICATION_CREDENTIALS` or workload identity for the backend. Frontend/backend project IDs must match; never set `FIREBASE_AUTH_EMULATOR_HOST` on production. Preserve signature verification before accepting webhook events.

Do not switch off mock mode or make paid image-generation calls merely to run routine checks. Enable real generation deliberately when requested, with credentials and model access configured.

Exclude credentials, SQLite databases, uploaded images, generated customer outputs, bytecode, dependencies, and build artifacts from commits. Decorative website assets under `public/images/` belong in source control; customer output under `backend/generated/` does not. Preserve existing user changes and runtime data.

The current release targets a free preview with mock generation. Quotas, persistent job recovery, owner-scoped deletion, and retention are implemented. SQL 002 activation, public hosting/provider verification, business contact details, real generation evaluation, payments if charging, and production WhatsApp delivery remain launch steps. Authentication and owner-scoped file access are implemented; they do not make the remaining infrastructure production-ready. Job IDs are tracking references, not authorization. The database is authoritative for queued jobs; mock attempts recover after lease expiry. A potentially billed interrupted real attempt requires review. Do not describe the app as production-ready without addressing these gaps.

## Preview Hosting and Controls

See `docs/LAUNCH_PLAN.md` for the execution plan. Firebase Hosting is the frontend
and `render.yaml` defines a free Docker API service. Keep secrets in runtime env
or Render secret files, and keep `GENERATION_MODE=mock` for this preview. Run SQL
002 and the clock repair in SQL 003 before restarting updated cloud code. Default quotas are 5/user/day,
50 globally/day, 15 seconds between requests, and one active job per account.
Idempotency keys are scoped to owner and photo/preferences fingerprint. Terminal
requests can be deleted through owner-checked DELETE `/jobs/{job_id}`. Retention
hides new requests after 30 days and retries private-file cleanup hourly while the
service runs. Legacy imports and external backups require separate handling.
Free hosting can sleep; do not promise continuous generation or exact cleanup
timing. `/privacy` describes the preview's data use and deletion controls.

## Website Pilot and Guided Questions

See `docs/WEBSITE_PILOT.md` for the proposed seven-day, five-participant website-only
workflow pilot. Those are planning defaults, not scheduled invitations. Keep
mock generation for this phase. All five guided questions remain visible in the
website. Product-only mode disables age, skin tone, and outfit with an explicit
not-applicable option. Female/Male modes enable those controls. The fifth website question is intended image use (`use_case`), with Product catalog,
Instagram post, and WhatsApp sharing choices. Background controls were removed
from new website briefs; legacy background/style API inputs remain supported.
The prompt uses intended use to guide composition. Continue omitting
inapplicable model answers from product-only requests and review summaries.

Day 0 live checks and remaining blockers are recorded in `jewel-catalog-mvp/docs/PILOT_RUN_2026-11-22.md`. The SQL clock repair is active in Supabase; 32 live API checks and a local process-restart recovery check passed using synthetic fixtures, which were removed. Public deployment and browser/provider delivery checks remain pending.

Daily image-request quotas are disabled at the user's request: `DAILY_USER_LIMIT=0` and `DAILY_GLOBAL_LIMIT=0`. Positive values re-enable caps. Supabase RPC sends NULL for disabled quotas, which existing SQL functions skip. Cooldown, active-request limits and idempotency remain enabled. This supersedes earlier daily pilot caps.

## Wallet and Plans

`/wallet` is authenticated; `/plans` is public. Wallet is next to Home. Ten welcome
credits are granted once per Firebase UID on first verified wallet access, including
existing accounts. A real job atomically reserves one credit; completion spends it,
failed/mock completion refunds it once, and ordinary mock jobs are free. Deleting
completed jobs does not refund. Balances/ledger are backend-owned, never localStorage.
Supabase migration 004 is required and was applied/verified live on 2026-11-23;
SQLite initializes equivalent triggers. Real submission fails closed without the
wallet RPC. Preserve atomicity, idempotence, nonnegative balances and ledger history.
Plans: ₹99/10 credits (listed ₹199), ₹999/120 (₹1,999), ₹9,999/1,300 (₹19,999).
Checkout remains disabled at the user's request. Do not add a fake purchase-credit
endpoint or credit on a client callback. See `jewel-catalog-mvp/docs/WALLET_AND_PLANS.md`.

## Business Suite

`jewel-catalog-mvp/docs/BUSINESS_SUITE.md` supersedes older signup-credit guidance.
New owners require linked Google plus verified phone and consent before the
one-time 10-credit grant. Wallet viewing never grants; customers receive no credits.
SQL 005 preserves existing balances/legacy generation access and is required for
cloud suite operations. Firebase provider identities come from verified ID tokens.
Never replace phone linking with a second sign-in for an already signed-in user.

Owner routes are `/business`, `/business/catalog`, `/business/customers`; the
customer app is `/shop/{slug}/` with collection/product subroutes. `/admin/leads`
and `/suite/admin/leads` require `ADMIN_UIDS`; never infer admin from an email
submitted by the browser. Every private operation enforces its shop/account scope.
Public responses expose only published catalogs, never contact records or originals.
Only owned completed generations can become products; copy outputs to separate
private catalog objects so generation retention cannot remove published images.
Customers browse anonymously; verified phone + sharing consent gates favourites
and callbacks. Marketing consent stays optional. No automatic contact is sent.
Shop manifests use unique stable IDs/scopes. The `/shop/` worker caches shell
assets only; keep contacts/private APIs network-only. Public catalog HTTP caching is bounded to 30 seconds as authorized below. HTTPS/public
origins and real-device installation checks remain deployment prerequisites.
`/suite/owner/share-link` supplies the canonical customer URL used by both Copy
link and QR generation. Disable sharing for local/insecure origins, demo Auth and
unpublished shops/collections; preserve local preview. Require public HTTPS web
and API origins before customer QR creation. Configuration checks do not prove
reachability. See `jewel-catalog-mvp/docs/PUBLIC_SHOP_SETUP.md` for deployment.

## Free Local Testing

`npm run dev:free` runs `scripts/free_test.py`: demo Auth at 9099, a separate
SQLite/mock API at 8001 and Vite at 5174. Never replace production `.env` settings
to enable this mode. The demo project is `demo-jewel-free-test`; backend auth uses
anonymous credentials and rejects emulator use with real project IDs or production.
OTP display is guarded by development mode plus a demo project/emulator setting.
Demo storage is ignored under backend/backups; fresh runs do not modify old data.
`npm run dev:test-images` explicitly opts the isolated test backend into billed
image generation using only the image key/model from backend `.env`; phone codes
remain local/free. Never give that key to Vite or the emulator. The normal free
launcher remains mock-only. `--resume` reuses a demo runtime and its exported
identities; normal shutdown exports accounts before stopping services.
Completed result/history views offer **Add to my shop app**, including category,
optional price and publication state. Adding/updating a catalog product costs no
extra credit. Preserve owner checks and keep mock/unfinished jobs ineligible.
See `jewel-catalog-mvp/docs/FREE_TESTING.md`. Never register a real person's number
as a production test number or treat emulator verification as real phone ownership.


## Public Navigation and Account Tools

The public homepage combines Home, How it works (`/#how-it-works`), Examples
(`/#gallery`), and Plans (`/#plans`). Keep plans as a reusable homepage section;
legacy `/plans` links redirect to `/#plans`. The protected `/studio` navigation
label is Generate image. Keep Wallet and shop/catalog/customer tools in the
signed-in profile dialog; admin links remain role-gated. Wallet balance and
ownership/credit rules are unchanged, and buying credits remains disabled.

## Caching

See `jewel-catalog-mvp/docs/CACHING.md`. Cache only explicitly public responses.
The user explicitly permits up to 30 seconds of stale published shop JSON, rates
and catalog images, including after unpublishing. Preserve that maximum across
origin hits, browser and CDN layers; no stale-on-error. Owner mutations invalidate
origin entries, with shared Redis revisions across API instances. Misses read the
configured main database/private catalog storage; never fall back from Supabase
to SQLite. Private accounts, wallets, leads, originals/results and owner previews
remain no-store. The shop service worker remains shell-only; public HTTP caching
is separate. Icon access still checks publication on every request before using
its render cache. Plans have a 60-second browser/shared cache with ETags.

`REDIS_CACHE_URL` enables optional shared public caching, with local bounded
fallback on Redis failures. Keep it on a separate instance from the Celery broker.
`deploy/nginx.conf` allowlists only public plans/catalog/image paths for edge
caching; bypass Authorization/cookies and preserve Origin/query variation. Keep
all other API paths uncached. Firebase Hosting policies require deployment and
do not configure Vite. CDN headers alone do not provision an API CDN.

## Customer Shop Landing Page

`/shop/{slug}/` is the customer welcome page reached by the shop QR. Preserve
anonymous browsing, the hamburger category dialog and shareable category query
links. Categories and hero/category images come only from published products.
`ShopFrontSettings.tsx` edits public shop details and dated 22K/24K INR-per-gram
rates through owner-scoped PUT `/suite/owner/storefront`. They live in existing
shop JSON on SQLite/Supabase; no new SQL migration is needed. Shop renaming and
publication changes must preserve these fields. Never publish the owner's
verified contact claims automatically; only the explicitly entered public number
belongs on the customer page. Rate dates use India time, reject future dates and
show an older-date warning rather than today's label. Rates are shop-entered,
never represented as an automatic market feed. Public catalogs use browser/CDN/origin caching for up to 30 seconds and refresh
on return to a visible tab and every minute while visible; failed refreshes
remove displayed catalog content after a network attempt. Keep image generation and QR hosting
guards unchanged. See `jewel-catalog-mvp/docs/CUSTOMER_STOREFRONT.md`.

## Generation to Catalog Preview

The studio exposes My shop catalog and Preview my shop in a new tab so selected
uploads and active requests remain in place. Completed results/history still use
Add to my shop app; after saving, Preview image in my shop opens the selected
category and highlights the saved product. Mock/unfinished results stay ineligible.
`/business/preview` is an authenticated owner view of the customer layout, including
draft products and unpublished shops. Use owner-scoped catalog/image APIs and
revoked-on-unmount blob URLs; never route private images through public endpoints,
install the public PWA from preview, or allow customer actions there. The public
`/shop/{slug}/` retains publication checks. Keep AddToShop's close handler guarded
against queued cleanup close events when React StrictMode reopens the dialog.
See `jewel-catalog-mvp/docs/GENERATION_TO_SHOP.md` for the workflow and verification.

## Catalog Drag-and-Drop Editing

`CatalogBoard.tsx` supports dragging finished owned generations into the add form,
reordering product cards, and confirmed catalog removal. Keep phone/keyboard move
buttons and confirmation before product publication. New drag picks start as drafts.
PUT `/suite/owner/catalog/order` validates the full unique active product ID set.
Layout lives in a private `kind=catalog_layout` record in existing collections
storage; exclude it from collection lists. Public catalog order follows it, while
explicit collection order stays independent. No SQL migration is needed.
DELETE `/suite/owner/products/{pid}` marks an owned product removed/unpublished,
hides its images and visible collection references, and preserves the original
generation, catalog asset and credits. Available completed generations may be
added again deliberately. Preserve owner checks, mutation locking, optimistic
order rollback and authenticated thumbnail blob cleanup. Finished-image drag
sources allow copy/move compatibility; no source generation is moved or deleted.
See `jewel-catalog-mvp/docs/CATALOG_EDITING.md`.

The catalog board appears before the product form. Studio's **Drag & drop catalog**
link targets `#catalog-board`; scroll to it after loading with enough clearance
for the sticky header. Account-load failures use `AccountAccessNotice`: Check
again retries without signing out; Sign in again explicitly signs out and opens
`/signin`. Preserve account gates and do not clear sessions for network failures.

## Global Exception Recovery

Unhandled UI/render/event/promise/bootstrap and preload failures redirect to
`/error`. Keep RecoveryPage independent of AuthProvider, Firebase, API calls and
SiteChrome. Use an allowlisted same-origin retry pathname; never place tokens,
queries, raw exception text or stack traces in recovery links. Preserve shop
return context, storage-blocked fallback and redirect-loop protection. Expected
handled API/auth/validation errors retain local recovery controls, and AbortError
cancellations do not redirect. Do not automatically replay a failed mutation.
HTTP middleware returns a generic private/no-store JSON 500 and error reference
for unexpected pre-response exceptions, with CORS only for configured origins.
Log exception class/reference without sensitive messages. Keep specific HTTP
statuses and service handlers intact. Worker failures still use job state.
See `jewel-catalog-mvp/docs/ERROR_RECOVERY.md`.

## Public About, Articles and Video Content

`/about/`, `/learn/` and `/learn/{slug}/` are public marketing routes independent
of AuthProvider/Firebase/API startup. Keep protected studio/business gates intact.
`src/content/productContent.ts` owns original guides and future product videos;
`MarketingPages.tsx` owns their responsive layout. Preserve honest preview limits,
accurate article dates and editorial-artwork labeling. Do not fabricate company,
customer or performance claims. The video section is prepared but empty at the
user's request; show coming soon without a fake player or VideoObject. Real
videos require actual YouTube IDs, thumbnails, upload dates and transcripts.

`npm run build` prerenders content pages using `scripts/build-content.mjs`; retain
the generated HTML directory indexes before SPA fallbacks. Hydrate the same React
components and keep recovery routes independent. `VITE_SITE_URL` must be the real
public HTTPS origin for canonical URLs, breadcrumbs and sitemap generation; do
not invent a hostname when unset. Keep metadata/schema aligned with visible text.
Run `npm run build` and `npm run check:content` after content/layout changes and
check production-preview hydration, raw HTML and phone navigation. Publishing,
Search Console/indexing and actual video playback require external verification.
See `jewel-catalog-mvp/docs/ABOUT_AND_SEO.md`.

## Optional Redis/Celery Job Execution

`JOB_EXECUTOR=inline` remains the default; `celery` requires backend-only
`CELERY_BROKER_URL`, a separate worker and exactly one Beat scheduler. API startup
runs neither inline generation nor retention in Celery mode. Website and mock
WhatsApp submissions notify only after durable persistence; a broker failure must
not turn an accepted submission into a 500 or trigger duplicate uploads. Beat
sweeps pending/expired mock work every 15 seconds and schedules hourly retention.
The database remains authoritative for status, atomic claims, credits and bounded
retries. Preserve heartbeats, late-ack duplicate safety, source-ready checks and
non-replay of potentially billed interrupted real attempts. Celery carries job
references only; JSON-only serialization, no result backend, no account payloads.

`compose.yaml` provides an optional Linux worker/Beat/API, non-evicting persistent
broker, separate evicting public cache and local edge proxy. It uses mock mode and
its own shared SQLite/files volume; never point separate workers at independent
SQLite stores. Hosted separate machines use Supabase/private storage. The free
launcher explicitly stays inline with Redis disabled. Never expose Redis ports or
connection secrets to frontend code. No paid Render worker or hosted CDN is
provisioned automatically. Native Windows Celery is unsupported; use Docker/Linux.
See `jewel-catalog-mvp/docs/ASYNC_JOBS.md` for commands, checks and limits.

## Database Indexes

SQLite initializes additive indexes from `app/database_indexes.py` only after
column/table upgrades; preserve records, unique indexes and ownership. Supabase
uses `006_query_indexes.sql` after 001-005; local PostgreSQL verification does not
mean the cloud migration is applied. Queue indexes cover active source-ready
jobs and expired leases; keep the explicit active-status predicate, atomic claim,
retry timing and interrupted-real handling. SQLite reservations use indexed SQL
counts/existence under BEGIN IMMEDIATE, preserving error order and disabled
quotas. Never change ownership or credit rules to improve query plans.

Shop indexes match shop/creation/ID lists and scoped callback limits. Category
values are JSON filtered in application code; do not add unused expression
indexes or redundant primary-key/slug lookups. Run backend tests and actual
query-plan checks. The optional PGlite checker validates SQL 001-006, reruns,
claim safety and RPC permissions without cloud access. Document hosted migration
status and index-build locking; see `jewel-catalog-mvp/docs/DATABASE_INDEXES.md`.

## Bulk Generation and Output Types

`/studio` defaults to Bulk & multiple styles; preserve the existing Single image
flow. `BulkGenerationForm.tsx` takes up to 10 photos (10 MB each, 50 MB input
combined, 100 MB normalized server limit) with one to four unique output types
per photo: standard product, product Close-up, Female model and Male model.
All five guided choices remain available per selected output. Product/close-up
model controls are disabled and omitted from requests. Save answers for every
photo, then review all output types/counts/credit cost before confirmation.
Only completed outputs support download and Add to my shop app.

POST `/batches` atomically reserves all child jobs/credits, writes each source
once, then activates all rows only when sources are durable. One credit per real
output; mock batches are free. `expected_mode` prevents an outdated free quote
from becoming a paid request. Enabled daily quotas count outputs; cooldown is
once per batch and active limits count distinct batch IDs or ungrouped job IDs.
This supersedes earlier one-active-row wording. Preserve single job behavior,
atomic credit rollback, error priority, idempotence and interrupted-real safety.

GET/DELETE `/batches/{id}` enforce the verified owner and no-store. DELETE only
cancels unactivated uploads, refunding once; it cannot cancel billable processing.
Ambiguous upload retries use the same key and frozen brief. Never automatically
resubmit a failed real output. Local source writes use atomic replacement. Keep
shared-original retention checks so deleting one output cannot remove its siblings'
source. Group tracking restores via backend-owned latest-history references;
never persist private drafts or identity to browser-local storage.

SQLite initializes the nullable batch column/index. Supabase needs SQL 007 after
001-006 before bulk operations; no silent fallback. Deploy API and workers together
for close-up prompts. SQL 007 is locally verified, not applied to live Supabase.
The optional PostgreSQL checker verifies reservations, credits and RPC grants.
See `jewel-catalog-mvp/docs/BULK_GENERATION.md` for API, limits and verification.

## Temporary Shared Demo

`scripts/temporary_share.py --demo` serves a built phone-responsive preview through
a temporary HTTPS tunnel. Preserve `PUBLIC_DEMO_MODE=1`, `APP_ENV=shared_demo`,
mock generation, empty provider/cloud/admin secrets and the dedicated ignored
`backend/backups/temporary-share/demo-data/` working directory. Real Firebase
custom tokens carry a random per-run scope and two-hour expiry. Do not expose
Auth emulator endpoints, invent verified Google/phone claims, or accept demo
tokens in ordinary APIs. Each visitor gets a separate demo shop, 10 noncash test
credits and a labelled imported sample result; new mock uploads still produce
no image. The demo endpoint caps issuance at 30 sessions per API process and
requires the exact web Origin. Production onboarding/credits/consent remain
unchanged. Customer actions in the demo store test records with no phone or
outbound contact. See `jewel-catalog-mvp/docs/TEMPORARY_SHARING.md`.
