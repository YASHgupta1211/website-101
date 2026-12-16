# Jewel Studio

A jewelry catalog-image studio built with React, TypeScript, and FastAPI. Sellers upload a product photo, answer guided styling questions, and request a new image using their original photo, preset instructions, and preferences.

The phase-one website focuses on image generation and credits. Premium Catalog remains available to the team for private development. See the [phase-one deployment and operations guide](jewel-catalog-mvp/docs/PHASE_ONE_LAUNCH.md) for the release gates, Razorpay settings, support and rollout.

**Default generation mode:** mock. Real generation must be deliberately enabled with provider credentials; mock requests save a prompt without creating an image. Styling examples are labelled separately from customer results.

## Current outlook

| Area | Implemented | Still needed |
| --- | --- | --- |
| Website | Landing page, protected studio, shop-management tools and customer catalogs/PWA shell | Public HTTPS hosting, domain and device installation checks |
| Accounts | Google/phone linking, phone-gated owner credits, customer phone signup and account profiles | Production popup/reCAPTCHA/SMS delivery verification |
| Catalog flow | Upload validation, guided preferences, confirmation, job tracking, comparison/download UI | Enable and evaluate real image generation |
| Privacy | Verified tokens, tenant-scoped catalogs/leads, consent, private images and generation retention | Operator account/catalog removal process and public-launch policy review |
| Reliability | SQLite/Supabase records, atomic credits, leased jobs, deletion/retention | Hosted verification, monetary spending limits and operational backups |
| WhatsApp | Image requests by chat: photo, guided questions, confirm, full-quality file back; one account per number with 2 welcome credits (tested with a fake Meta connection) | Live Meta, Firebase and Supabase checks, SQL 019, production number and message templates |

The app is under development; public hosting, provider delivery and real-device
installation still require verification. See the [business-suite guide](jewel-catalog-mvp/docs/BUSINESS_SUITE.md)
for owner onboarding, sharing catalogs, customer leads and deployment requirements.

## Features

- JPEG, PNG, and WebP uploads up to 10 MB, with server-side image validation and PNG normalization.
- Product-only photography or female/male adult models.
- Model age, skin tone, outfit, intended image use and optional extra wishes.
- A confirmation step before submitting a generation request.
- Job progress, explicit mock completion, readable errors, and connection recovery.
- Original/result comparison and PNG downloads for completed real generations.
- Google, passwordless email-link, and phone-code signup/sign-in through Firebase.
- Paginated account-owned creation history, with image previews and status recovery across devices.
- A responsive ivory, olive, and gold studio interface with custom icons and editorial artwork.
- Public About Us, three practical product guides and a prepared product-video section, with prerendered HTML and page-specific search metadata.
- WhatsApp image requests: a seller sends a photo, answers the studio's questions and receives the finished image as a full-quality file (see `jewel-catalog-mvp/docs/WHATSAPP.md`).

About and articles are available at `/about/` and `/learn/`. Set the real public
`VITE_SITE_URL` before building for deployment to generate canonical URLs and a
sitemap. See [About and SEO](jewel-catalog-mvp/docs/ABOUT_AND_SEO.md) for content
editing, adding real videos and verification details.

Profiles belong to authenticated accounts. New studio owners require linked Google, a verified phone and shop onboarding; legacy owner access and balances are preserved. Customer accounts cannot generate images or claim owner credits. Job status, originals, and results require authenticated owner access. Existing anonymous jobs are preserved but are not automatically assigned to a new account.

## Shop and customer tools

Owners use `/business` to set up a branded shop, `/business/catalog` to publish
completed generated images and collections, and `/business/customers` for private
customer leads and callback requests. Customers browse `/shop/{slug}/` freely and
verify their phone to save favourites or request contact. QR sharing and optional
home-screen installation are included during beta. `/wallet` and `/plans` show
credits and planned launch offers; checkout remains disabled. Platform leads at
`/admin/leads` require an explicit backend administrator UID allowlist.

Each customer shop has a landing page with public shop details, catalog imagery,
a hamburger category menu, and 22K/24K gold rates entered daily by the shopkeeper
in INR per gram. Categories reflect published products; dated rates clearly show
when they are older than today. Owners edit these from My shop. See the
[customer storefront guide](jewel-catalog-mvp/docs/CUSTOMER_STOREFRONT.md).

Generate image links directly to the catalog and a private shop preview in a new
tab, preserving the current upload. After saving a completed result, the preview
opens its category and highlights the saved image. Owners can preview drafts and
unpublished shops; customer access still requires publication. See the
[generation-to-shop workflow](jewel-catalog-mvp/docs/GENERATION_TO_SHOP.md).

In Catalog, drag a completed generated image into the add area, confirm its name
and category, then save. Drag product cards to rearrange the shop's display order,
or use the phone/keyboard move buttons. Removing a catalog product keeps its
original generation and credit history. See the
[catalog editing guide](jewel-catalog-mvp/docs/CATALOG_EDITING.md).

Unexpected application crashes open a standalone recovery page with safe retry
and Home/shop links. Recoverable API errors keep their existing controls. See
[exception recovery](jewel-catalog-mvp/docs/ERROR_RECOVERY.md).

## Requirements

- Node.js 20.19+ or 22.12+ and npm.
- Python 3.12+ and uv.
- An OpenAI API key and access to the configured image model only when deliberately enabling real generation.

## Run locally

First follow [Firebase setup](jewel-catalog-mvp/docs/AUTH_AND_DEPLOYMENT.md) and copy the frontend/backend `.env.example` files to `.env` with your project settings. Then open two terminals from the repository root.

**Frontend:**

```sh
cd jewel-catalog-mvp
npm ci
npm run dev
```

**Backend:**

```sh
cd jewel-catalog-mvp/backend
uv sync
uv run uvicorn app.main:app --reload
```

Keep the backend working directory as shown: the database, uploads, and generated files use relative paths. Both processes must run for the website flow to work.

| Service | Default address |
| --- | --- |
| Website | http://127.0.0.1:5173 |
| API documentation | http://127.0.0.1:8000/docs |
| Health check | http://127.0.0.1:8000/health |

Set the frontend API address with `VITE_API_URL` and backend CORS with `ALLOWED_ORIGINS`. Defaults allow local development on ports 5173 and 8000. Keep these aligned when changing ports or deploying.

On Windows PowerShell, use `npm.cmd` instead of `npm` if script execution policy blocks `npm.ps1`.

## Free preview launch

The selected preview uses mock generation, Firebase Hosting for the frontend,
Render Free for FastAPI, Firebase sign-in, and private Supabase data/storage.
[Launch plan](jewel-catalog-mvp/docs/LAUNCH_PLAN.md) tracks implemented work,
cloud setup, deployment commands, public checks, and costs. Apply SQL migration
002 before running the updated cloud backend. Default quotas and idempotency
prevent repeated submissions; persisted leases recover interrupted mock work.
Signed-in Studio creations stay saved until users delete them. Private-file
cleanup processes deletions while the service runs. Public deployment and
real-provider verification remain pending.

## Cloud data storage

Keep Firebase sign-in and use Supabase PostgreSQL for profiles, jobs, and mock
conversations plus private Storage for photos, results, and prompts. SQLite stays
the default until `DATA_BACKEND=supabase` is configured. Follow the
[Supabase setup and data migration guide](jewel-catalog-mvp/docs/SUPABASE_SETUP.md)
to create the schema and copy existing data before switching. Cloud integration has been connected and migration verified in the local setup.
New environments need their own credentials and schema checks. Job claims and leases are stored in the database after applying SQL 002.

## How requests work

```text
Firebase sign-in -> Verified token -> Photo + preferences
                                             |
                                             v
                          Backend validation -> SQLite/Supabase job + persistent claim
                                             |
                                             v
                           Worker -> Prompt builder -> Generation service
                                             |
                                             v
                           Status/result <- Website polls by job ID
```

A job ID identifies one generation request. The database stores its status, image path, and preferences. The worker processes queued requests separately from the upload response.

### Mock mode

`GENERATION_MODE=mock` is the current default. The worker writes a prompt to `backend/generated/<job_id>.txt` in SQLite mode or private Supabase Storage in cloud mode, reports `mock_completed`, and does not call the image API. The website stops polling and explains that no image was generated; download remains disabled.

### Real generation

To enable real image editing deliberately:

1. Add `OPENAI_API_KEY=your_api_key` to `jewel-catalog-mvp/backend/.env`, preserving the Firebase and other existing settings.
2. Confirm access to the model configured in `backend/app/services/image_generation.py`.
3. Deliberately set `GENERATION_MODE=real` and restart the backend after approving a testing budget and configuring provider spending limits.

The current service submits the original image and constructed prompt to the image-edit API, requesting a high-quality 1024 x 1024 PNG. Provider calls incur charges. Routine tests use mock output and require no paid API calls.

## API overview

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Basic availability check |
| GET / PUT | `/me` | Read/update the signed-in account profile |
| GET | `/jobs` | List the signed-in account's jobs |
| POST | `/jobs` | Submit an image and preferences; returns a job ID |
| GET | `/jobs/{job_id}` | Retrieve status |
| GET | `/jobs/{job_id}/source` | Retrieve the normalized original photo |
| GET | `/jobs/{job_id}/result` | Download the result of a `completed` job |
| GET / POST | `/webhooks/whatsapp` | Verify subscription / receive signed messages for the WhatsApp bot |

Use `/docs` to explore the API. Job and profile endpoints require `Authorization: Bearer <Firebase ID token>`. Job routes require verified email or phone ownership; health and signed live webhooks remain public.

`POST /jobs` accepts multipart `image` and optional JSON-encoded `preferences`, for example:

```json
{
  "model_type": "Female",
  "age_range": "Mature adult",
  "skin_tone": "Choose for me",
  "outfit": "Traditional",
  "background": "Luxury studio"
}
```

For product-only images, submit `model_type: "Product only"` and a background. Hidden model answers are omitted from saved product-only preferences. Unsupported values are rejected. Legacy `style=ivory|sand|midnight` uploads still work when preferences are absent.

Worker statuses are `received`, `processing`, `completed`, `failed`, and `mock_completed`; the frontend also recognizes `queued`. Only `completed` has an image download. On startup, older job tables receive the missing `preferences_json` column without deleting existing rows; missing historical answers are not reconstructed.

## WhatsApp development

The webhook supports verification using `WHATSAPP_VERIFY_TOKEN` and signature validation using `WHATSAPP_APP_SECRET`, configured in `backend/.env`.

Authenticated development-only mock endpoints under `/webhooks/whatsapp/mock` allow starting a session, uploading a photo, answering guided questions, and creating a queued job. Use the API documentation with a Firebase bearer token to explore the development flow. The legacy HTML harness has not been updated for authenticated requests. Mock endpoints are disabled with `APP_ENV=production`.

With `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` set, the live webhook runs the WhatsApp bot: it downloads the photo, asks the guided questions, reserves one credit on Confirm and sends the result back as a full-quality PNG file. It needs Supabase SQL 019 in the cloud. Setup and the pending live checks are in `jewel-catalog-mvp/docs/WHATSAPP.md`. Meta production onboarding remains future work.

## Project layout

```text
AGENTS.md                           Contributor and agent guidelines
jewel-catalog-mvp/
  src/App.tsx                       Landing page and protected catalog dashboard
  src/AuthPage.tsx                  Google, email-link, and phone signup/sign-in
  src/AuthContext.tsx               Firebase session and account profile state
  src/SiteChrome.tsx                Shared navigation, account dialog, and footer
  src/api.ts                        Authenticated requests and token refresh
  src/styles.css                    Responsive studio design
  public/images/                    Decorative artwork and generation provenance
  backend/app/main.py               FastAPI app, validation, database, and endpoints
  backend/app/auth.py               Firebase verification and access guards
  backend/app/worker.py             Queue processing and mock/real generation
  backend/app/services/             Preferences, prompts, and image-edit integration
  backend/app/routers/whatsapp.py    Webhook security and mock conversations
  backend/app/whatsapp_bot.py       WhatsApp image requests and result delivery
  backend/tests/                    Isolated API and worker checks
  backend/test_pipeline.html        Legacy harness without auth-token support
  docs/AUTH_AND_DEPLOYMENT.md        Firebase setup and launch prerequisites
  firebase.json                     Local Auth emulator and SPA hosting rewrites
```

Runtime data is stored in `backend/jobs.db`, `backend/uploads/`, and `backend/generated/`. Keep runtime files out of source control.

## Verification

From `jewel-catalog-mvp/`:

```sh
npm run build
```

From `jewel-catalog-mvp/backend/`:

```sh
uv run python -B -m unittest discover -s tests -v
```

The current backend suite contains 18 tests using temporary databases/uploads and fake provider output. They cover validation, preference persistence, product/model prompts, mock completion, worker failures, source/result retrieval, and the WhatsApp mock flow.

For UI changes, check desktop and phone layouts, upload validation, conditional questions, review/edit/confirm, terminal statuses, refresh/history recovery, and connection-error recovery. There is no configured frontend test framework or coverage threshold.

### Last implementation verification

The production build and 18 backend tests passed during the authentication
implementation. Desktop/mobile browser checks exercised Google sign-in,
passwordless email-link completion, phone-code signup, incorrect-code recovery,
private image retrieval, refresh/history restoration, and cross-account isolation
against the official Firebase Auth emulator. No real email/SMS or paid image calls
were used. These results do not establish live-provider or production readiness.

## Before a public launch

This release targets an invited mock preview. Quotas, idempotency, persistent job leases, and deletion/retention are implemented and require SQL 002 in cloud environments. Public hosting, deployed sign-in verification, provider spending limits, real image evaluation, and production WhatsApp delivery remain release steps. Job IDs are tracking references; verified ownership controls access. Free hosting can sleep, delaying job recovery and cleanup until it wakes.

Keep secrets on the backend and out of `VITE_` variables, logs, and commits. Do not commit credentials, databases, uploaded photos, generated customer outputs, bytecode, dependencies, or build artifacts.

See [application notes](jewel-catalog-mvp/README.md), [artwork provenance](jewel-catalog-mvp/public/images/README.md), and [repository guidelines](AGENTS.md) for more detail.

See [authentication setup and deployment checklist](jewel-catalog-mvp/docs/AUTH_AND_DEPLOYMENT.md) for Firebase project creation, Google/email/phone providers, SMS billing, local emulation, and the remaining public-launch requirements.

## Optional background workers and public caching

Image generation and retention can run in separate Redis/Celery processes with
durable database recovery. The free development launcher stays inline/mock.
Public shop catalogs, images and gold rates may be cached for up to 30 seconds;
accounts, credits, leads and generation files remain private/no-store. Cache
misses read the main data source on the server.

See [Redis/Celery setup](jewel-catalog-mvp/docs/ASYNC_JOBS.md) and [browser/CDN caching](jewel-catalog-mvp/docs/CACHING.md).
The optional root `docker compose up --build` stack requires Docker with Linux
containers. No hosted Redis, worker or CDN was provisioned by these changes.

Database indexes cover queue polling, history, reservation limits and scoped shop
queries. SQLite initializes them on startup. Supabase migration 006 is prepared
and locally verified but has not been applied to the cloud project. See
[database indexes](jewel-catalog-mvp/docs/DATABASE_INDEXES.md).

## Bulk photos and multiple styles

Generate image now accepts up to 10 photos. Answer guided questions for each photo
and choose product, close-up, female-model and/or male-model outputs independently.
Review the whole batch before submission; each live output uses one credit and
mock outputs are free. The durable queue continues after closing the tab.
Completed outputs keep comparison, download and Add to my shop app.

SQLite upgrades on startup. The user confirmed Supabase SQL 006/007 applied on
1 December 2026. See [bulk-generation setup](jewel-catalog-mvp/docs/BULK_GENERATION.md).

## Provider queue update

Real image generation now supports shared database pacing and delayed retries for
temporary provider rate limits. Supabase needs migration **008** after 001-007;
mock mode remains the default. See
[provider queue setup](jewel-catalog-mvp/docs/PROVIDER_QUEUE.md).
