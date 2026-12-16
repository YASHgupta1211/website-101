# Jewel Studio — Catalog MVP

React + TypeScript website with a FastAPI backend for jewelry catalog images.

## Pages and setup status

- `/` is the public landing page with jewelry styling references.
- `/signin` handles Google, passwordless email links, and SMS-code signup/sign-in.
- `/studio` is the protected catalog dashboard and account-owned request history.

The Firebase integration is implemented and has been tested with the local Auth
emulator. A real Firebase project, provider configuration, credentials, and
production hosting still need setup. Generation currently produces mock prompt
files rather than images. See the [project overview](../README.md) for the overall
status and the [setup guide](docs/AUTH_AND_DEPLOYMENT.md) for activation steps.

## Current flow

- Sign up or sign in with Google, a passwordless email link, or a phone verification code.
- Upload a JPG or PNG photo up to 5 MB.
- Choose product-only photography or a female/male adult model.
- Choose the intended image use (product catalog, Instagram post, or WhatsApp sharing); model requests also collect age range, skin tone, and outfit.
- Review the photo filename and preferences before submitting.
- Track queued, generating, ready, failed, and mock-completed requests.
- Compare the original and generated image and download a PNG.
- Reopen your latest 12 account-owned requests, including on another device.

Firebase verifies identities; the backend scopes jobs, original photos, results,
and profiles to the signed-in account. Configure a Firebase project before using
sign-in: see [authentication setup and launch checklist](docs/AUTH_AND_DEPLOYMENT.md).
No real project or billing account is created by the code. Without configuration,
the landing page works and protected resources remain unavailable.

Durable queue recovery and request controls are implemented. WhatsApp image
requests are built and tested with a fake Meta connection, but not yet checked live
(see `docs/WHATSAPP.md`). Payments and a production WhatsApp number remain launch
work. Generation is still in mock mode.

## Run locally

Use Node.js 20.19+ or 22.12+, npm, Python 3.12+, and uv.

Before signing in, copy the frontend and backend `.env.example` files to `.env`
only if those files do not already exist. Fill in the Firebase settings or use the
local emulator instructions. Preserve existing secrets and configuration when
adding settings. On PowerShell, use `npm.cmd` if `npm.ps1` is blocked.

From `jewel-catalog-mvp/`:

```sh
npm ci
npm run dev
```

From `jewel-catalog-mvp/backend/`, in another terminal:

```sh
uv sync
uv run uvicorn app.main:app --reload
```

The frontend uses `VITE_API_URL`, defaulting to `http://127.0.0.1:8000`. Keep the backend working directory
as shown because its SQLite database, uploads, and results use relative paths.
Startup upgrades older databases with preference/ownership metadata and the users
table. Legacy anonymous requests remain stored but are not automatically assigned
to new accounts.

## Supabase data storage

Set up cloud PostgreSQL and private image storage using the
[Supabase guide](docs/SUPABASE_SETUP.md). `DATA_BACKEND=sqlite` preserves local
operation. After running the supplied SQL and copying existing records/files,
select `DATA_BACKEND=supabase`. Firebase sign-in and API routes remain the same.
Cloud outages fail closed without falling back to the local database.

## Generation modes

`GENERATION_MODE=mock` is the current default in the backend environment. Mock jobs save
the assembled prompt under `backend/generated/<job_id>.txt` in SQLite mode or in the private Supabase bucket in cloud mode and stop at
`mock_completed`. The website explains that no image was generated and disables
the image download.

Real image editing is implemented in the image-generation service but is not
exercised by routine checks. To enable it deliberately, set `GENERATION_MODE=real` and configure `OPENAI_API_KEY` in `backend/.env`. Provider calls incur
charges; confirm model access before enabling. Never put secrets in frontend code.

## API compatibility

`POST /jobs` accepts multipart `image` and optional JSON-encoded `preferences`.
Preferences include `model_type` (`Product only`, `Female`, or `Male`) and
`background`, plus `age_range`, `skin_tone`, and `outfit` for model images.
Unsupported values are rejected; hidden model choices are omitted from saved
product-only preferences. Legacy `style=ivory|sand|midnight` uploads still work
when `preferences` is absent. Explicit preferences take precedence over style.

`GET /jobs` lists account-owned requests, `/me` reads or updates the profile,
and `GET /jobs/{job_id}` reports status, `GET /jobs/{job_id}/source` serves the
normalized original, and `GET /jobs/{job_id}/result` serves completed image output.
All job and profile endpoints require a Firebase bearer token. Generation and
job access additionally require verified email or phone ownership. The WhatsApp
mock also requires authentication and is disabled with `APP_ENV=production`.
The live webhook retains signature checks. With Meta credentials set, it runs the
WhatsApp bot: one account per phone number, the guided questions, Confirm, and the
result sent back as a full-quality PNG file. See `docs/WHATSAPP.md`.

## Verification

Public `/about/` and `/learn/` pages explain the product and include three original
guides. The video section is prepared and marked coming soon until real videos
are supplied. `npm run build` also prerenders these pages into complete HTML.
Set `VITE_SITE_URL` to the public HTTPS origin for canonical URLs and a sitemap.
See [About, articles and SEO](docs/ABOUT_AND_SEO.md).

From `jewel-catalog-mvp/`:

```sh
npm run build
npm run check:content
```

From `jewel-catalog-mvp/backend/`:

```sh
uv run python -B -m unittest discover -s tests -v
```

The 18 backend tests use temporary storage and fake provider output. They cover upload
validation, each presentation mode, saved preferences, mock completion, failures,
original/result retrieval, and the existing WhatsApp mock conversation.

For browser checks, upload a photo, choose each presentation mode, review the
summary, confirm, and refresh. Check that mock completion stops polling, history
reopens the original request, unavailable services offer a status recheck, and
the form and comparison remain usable at phone widths.

## Authentication checks

The backend suite also covers missing/invalid/revoked sessions, disabled users,
unverified emails, phone accounts, profile isolation, cross-account resource
access, safe migration of legacy jobs, and production mock restrictions.
Google, email-link, and phone flows were exercised locally with Firebase's
Authentication emulator; real provider configuration and delivery must still be
verified on your Firebase project. See the setup guide for emulator commands,
Firebase Console steps, environment variables, and production prerequisites.

## Next launch milestones

1. Configure Firebase and verify real Google, email-link, and phone flows.
2. Deliberately enable real generation and evaluate jewelry fidelity.
3. Add durable job recovery, per-user quotas, rate limits, and spending controls.
4. Deploy with HTTPS, persistent private storage, backups, monitoring, and retention rules.
5. Run an invited website pilot, then verify WhatsApp requests live (`docs/WHATSAPP.md`).

The previous implementation passed its production build, backend suite, and
Auth-emulator browser checks. This documentation update does not rerun those
checks or activate external services.

## Free preview deployment

See [the launch plan](docs/LAUNCH_PLAN.md) for Firebase Hosting and Render setup.
Run `backend/supabase/migrations/002_launch_controls.sql` before updated cloud
startup. `GENERATION_MODE=mock` is the default. Quotas, idempotency, persistent
claims, and owner-checked deletion are enforced by the backend. The dashboard
includes deletion controls and `/privacy` explains retention. Free hosting can
sleep, so worker recovery and cleanup resume when the service becomes active.

## Shop suite

See [the business-suite guide](docs/BUSINESS_SUITE.md) for Google/phone owner
onboarding, one-time credits, catalog publishing, collections, QR sharing, customer
favourites and callback leads, and per-shop installable web apps. Supabase needs
migration 005. Shop signup now gates new credits on a verified phone; existing
balances remain. Catalog copies survive generation-history cleanup. Checkout is
still disabled and public HTTPS/device installation remain launch checks.


## Homepage and account navigation

Home, How it works, Examples, and Plans are sections of the public homepage.
Public navigation uses anchors; existing `/plans` bookmarks redirect to
`/#plans`. Generate image opens the protected `/studio` workflow. The signed-in
profile dialog contains account details, Wallet balance/access, My shop, and
owned catalog/customer tools. Platform leads remain visible only to admins.
Wallet access, onboarding, and credit accounting still use the existing backend
rules. Plan purchases remain disabled.

## Browser and server caching

Public plans are cached for 60 seconds with ETag revalidation. Shop icon renders
use a bounded five-minute server cache while checking publication on every
request. Account data, wallets, jobs and catalog content stay uncached. Firebase
Hosting rules retain immutable caching for fingerprinted assets and revalidate
HTML and marketing images. Those static rules apply after hosting deployment.
See [cache policies and verification](docs/CACHING.md) for details.

## Customer shop landing page

The shop QR opens `/shop/{slug}/`: a branded welcome with catalog photos, basic
shop details, daily shop-entered gold rates, and a hamburger menu of published
product categories. Category links show matching photos and survive refresh.
My shop includes public address/contact/hours and a 22K/24K rate editor in INR
per gram. Older rates carry a date and warning; missing rates are not invented.
See [the customer storefront guide](docs/CUSTOMER_STOREFRONT.md) for editing,
publication, refresh behavior and remaining QR deployment checks.

## Generate, add to catalog, preview

Generate image now links directly to My shop catalog and a private shop preview.
The links open in new tabs to preserve the selected photo and generation state.
After **Add to my shop app**, **Preview image in my shop** shows its category and
highlights the saved product. `/business/preview` also supports drafts and
unpublished shops through authenticated owner APIs. Public shop access still
requires publication. See [the workflow guide](docs/GENERATION_TO_SHOP.md).

## Drag-and-drop catalog editing

Catalog now has a finished-image tray, a drop area that fills the add form, and
reorderable product cards. Order saves to the backend and is used in private
preview and the public catalog. Move buttons provide phone and keyboard access.
Removal requires confirmation and hides the product from the catalog/collections
without deleting its generation or changing credits. See
[catalog editing](docs/CATALOG_EDITING.md) for behavior and persistence details.

## Exception recovery

Unhandled UI/async/bootstrap errors open `/error`, independent of Firebase and
the API, with safe retry and Home/shop return links. Existing validation, network
and sign-in errors keep local recovery controls. Unexpected API exceptions return
a private, uncached JSON 500 with a reference rather than exposing internal text.
See [the recovery guide](docs/ERROR_RECOVERY.md).

## Optional background workers and public caching

Image generation and retention can run in separate Redis/Celery processes with
durable database recovery. The free development launcher stays inline/mock.
Public shop catalogs, images and gold rates may be cached for up to 30 seconds;
accounts, credits, leads and generation files remain private/no-store. Cache
misses read the main data source on the server.

See [Redis/Celery setup](docs/ASYNC_JOBS.md) and [browser/CDN caching](docs/CACHING.md).
The optional root `docker compose up --build` stack requires Docker with Linux
containers. No hosted Redis, worker or CDN was provisioned by these changes.

Database indexes cover queue polling, history, reservation limits and scoped shop
queries. SQLite initializes them on startup. Supabase migration 006 is prepared
and locally verified but has not been applied to the cloud project. See
[database indexes](docs/DATABASE_INDEXES.md).

## Bulk photos and multiple styles

Generate image now accepts up to 10 photos. Answer guided questions for each photo
and choose product, close-up, female-model and/or male-model outputs independently.
Review the whole batch before submission; each live output uses one credit and
mock outputs are free. The durable queue continues after closing the tab.
Completed outputs keep comparison, download and Add to my shop app.

SQLite upgrades on startup. The user confirmed Supabase SQL 006/007 applied on
1 December 2026. See [bulk-generation setup](docs/BULK_GENERATION.md).

## Provider queue update

Image generation stays asynchronous, with shared real-provider concurrency,
request pacing and bounded retries for explicit temporary 429s. See
[PROVIDER_QUEUE.md](docs/PROVIDER_QUEUE.md) for settings and Supabase migration 008.
