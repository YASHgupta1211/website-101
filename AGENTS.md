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
- `public/images/studio-editorial.png` is decorative AI-generated hero artwork. Its provenance and prompt are in `public/images/README.md`. It is an editorial concept, not a customer result or evidence of product accuracy.
- `backend/app/auth.py` verifies Firebase ID tokens (including revocation/disabled-user checks) and enforces verified email or phone ownership. `docs/AUTH_AND_DEPLOYMENT.md` describes setup and public-launch prerequisites.
- `backend/app/main.py` defines FastAPI startup, upload validation, and job/status/source/result endpoints. `persistence.py` selects SQLite or Supabase repositories; `supabase_backend.py` provides backend-only REST and private object storage. `app/migrate_supabase.py` copies local data without deleting it. `docs/SUPABASE_SETUP.md` and `backend/supabase/migrations/001_catalog.sql` describe cloud setup.
- `backend/app/services/preferences.py` validates website catalog preferences. `prompt_builder.py` constructs separate product-only and human-model prompts; `image_generation.py` calls the image-edit API.
- `backend/app/worker.py` polls persisted jobs with atomic claims, expiring leases, and heartbeat renewal. `job_queue` is only a wake-up hint. `job_policy.py` defines quotas and deployment validation; `maintenance.py` handles deletion/retention. `backend/app/routers/whatsapp.py` handles webhook security and account-owned mock conversations.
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

Backend tests use Python's standard-library unittest with httpx ASGI requests, temporary storage, and fake provider output. They cover upload validation, preference persistence and rejection, product/model prompts, terminal mock and failure states, original/result retrieval, and the WhatsApp mock conversation. Do not use development data or paid provider calls in routine tests. Security tests cover missing/invalid/revoked tokens, unverified email, owner isolation, profile separation, and legacy migration. Firebase Authentication emulation uses a demo project without real SMS or email; never enable emulator settings on production. The current suite contains 58 backend tests across SQLite and simulated Supabase, including cloud failure and migration checks. There is no automated frontend test framework or coverage threshold. Prior browser checks used the official Auth emulator for Google, email-link, and phone signup without real messages; production provider delivery still needs verification.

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
assets only; keep APIs, contacts and catalog content network-only. HTTPS/public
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
