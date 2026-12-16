# Shop catalogs and customer apps

The current access and rollout rules are in [Image Studio and Premium Catalog](PREMIUM_CATALOG.md).
They supersede the original onboarding and welcome-credit rules below.

## Try the suite

1. Open **My shop** (`/business`). Sign in, link Google and verify your phone on
   the same account. Agree to contact storage, then save your shop name/colour.
   New eligible owners receive 10 credits once. Existing balances are preserved.
2. Open **Catalog** (`/business/catalog`). Select a completed generated image,
   name it, enter a category and optional INR price, then save. Mock outputs and
   another owner's images cannot be used. Review the private image preview.
3. Publish selected products and create named collections. Publish the shop from
   **My shop**. Copy its link or download a shop/collection QR. A draft shop's link
   intentionally returns unavailable until published.
4. Customers browse `/shop/{slug}/` without signup. Products have individual
   links; collections use `/shop/{slug}/collections/{id}`. Search/category filters
   and “Ask for price” work without an account.
5. Saving or requesting a callback asks for phone verification, name and explicit
   sharing consent. Promotional consent is separate and off by default. Existing
   Google users link their phone; phone-only customers sign in without credits.
6. **Customers** (`/business/customers`) shows that shop's contacts and callback
   requests. Mark callbacks New, Contacted or Closed. The app sends no automatic
   calls/messages. Customers can update their name/promotional choice in My details.
7. Customers choose **Add shop app**. Android uses its browser install menu/prompt;
   iPhone uses Safari → Share → Add to Home Screen. Installation is optional.

## Identity and private data

The backend trusts verified Firebase identities, not client UIDs or phone fields.
Google linking and phone linking preserve UID; credential conflicts require signing
in to the existing account rather than automatic merging. New owner onboarding
requires linked Google, verified email and phone, and recorded contact consent.
Owner and phone claims make the welcome award idempotent across retries/accounts.
An account may also shop as a customer without receiving another image bonus.
Customers save favourites on their device without signing in; verified phone and
consent are needed only to sync favourites to an account or request a callback
(see `CUSTOMER_STOREFRONT.md`).

SQL 005 replaces wallet-view grants with zero-balance wallet creation plus an
atomic owner-onboarding grant. Previously awarded wallets are recorded as legacy
owners at first migration; their balances and generation access are retained.
They must finish verified shop onboarding before publishing. Migration reruns
neither reset balances nor enrol new customers as legacy owners.

Shops, products, collections, owner leads, shop customers, favourites and callbacks
are private backend-managed tables. Each record carries a tenant and authenticated
actor reference. Customer records belong to their shop; public catalog responses
contain only published shop/product/collection fields. Platform administrators
require an explicit comma-separated `ADMIN_UIDS` allowlist; empty denies access.
The requested operator account was resolved and configured locally, not hardcoded
in public source. Production must configure its own allowlist.

Favourites and callback retries are idempotent. A callback key reused for another
product is rejected. Callback creation is atomically capped at five per customer
per shop in 24 hours. Phone numbers and lead records never appear in public URLs,
QR codes, manifests or service-worker caches. Authentication endpoints retain
Firebase's verification/abuse controls; production SMS delivery must be tested
deliberately and can incur provider charges.

Phone setup was corrected on 2026-11-23: the configured Firebase project had the
Phone provider disabled and an empty SMS allowlist. Phone sign-in is now enabled
with India (`IN`) as the only allowed SMS region. Billing was not modified and
could not be inspected with the current service credential. Firebase requires
billing for real SMS; local emulator/test-number checks do not prove SMS delivery.
The phone form now shows actionable error text and an optional sanitised support
code, resets expired sessions and creates a fresh security check after send
failures. No raw phone/token-bearing SDK response is displayed or logged.

## Catalog images and deletion

Adding a product copies its completed result into a separate private catalog
object. Deleting a Studio creation keeps its catalog copy and publication state.
Product metadata can
still be edited after the original history is gone. Unpublishing an item/shop
immediately rejects new public image/metadata requests; already downloaded files
cannot be recalled. Catalog/account removal is an explicit operator process;
customer/lead/credit records are not automatically removed with generation history.

## Installability and deployment

Run migrations **001–005**, in order. SQLite creates equivalent records on startup.
The operator applied 005 to the configured Supabase project during implementation.
Keep secrets outside frontend code; there is no cloud-to-local fallback.

Set backend `PUBLIC_WEB_ORIGIN` to the actual frontend origin and
`PUBLIC_API_ORIGIN` to the actual API origin. Local defaults are
`http://localhost:5173` and `http://127.0.0.1:8000`; these are not usable QR addresses
on another phone. In production both must be exact reachable HTTPS origins.
Set `ALLOWED_ORIGINS` and Firebase authorized domains to the frontend addresses.
`render.yaml` prompts for public origins and the admin UID allowlist.
Use [the public shop setup guide](PUBLIC_SHOP_SETUP.md) for the deployment sequence
and a mobile-data QR check. Sharing is disabled until both public origins use
HTTPS, demo Auth is absent, and the shop/collection is published. Copy-link and
QR download use the same owner-scoped `/suite/owner/share-link` address; local
preview remains available. Replace old localhost QR images after deployment.

Each shop gets a stable, unique manifest ID/start URL/scope and generated monogram
icons. Slugs stay fixed after naming changes so shared links keep working. The
shared `/shop-sw.js` controls only `/shop/`; Firebase Hosting serves the script
with no-cache headers. The worker caches only shell assets/offline help. Product
lists, prices and catalog images may use a bounded 30-second browser/CDN HTTP
cache as authorized by the owner; accounts and contact data remain network-only. Offline
launch shows a reconnect screen, not a stale catalog. Do not promise universal
install prompts, offline browsing or an App Store download.

## Verification and remaining launch work

Completed studio results and their history previews offer **Add to my shop app**.
The dialog loads the owner's categories, accepts a new category and optional price,
and saves a published product or draft. Existing products are updated, avoiding
duplicate entries. Publishing uses no extra credit. **Open my shop app** opens the
chosen category; both shop and product must be published for customers to see it.
Unfinished, failed and mock requests cannot be added.

The integration passed the production frontend build and all 88 isolated backend
tests. Live test API mode and the browser's billing banner were checked without a
paid image call. Category publication, repeat saves without extra credits and
owner isolation were verified with placeholder images; real-device installation
and the complete browser publish dialog remain manual pilot checks.

- All 83 backend tests passed, covering onboarding, one-time phone/account grants, existing balances,
  owner/customer access, publication and copies, collection isolation, favourites,
  callback consent/deduplication/throttling, admin checks, manifests/icons/QR.
- Real PostgreSQL checks in `backend/tests/sql/suite_checks.sql` validate migration
  behavior, no customer bonus, preserved balances, callback limits and role grants.
- 27 live checks passed with three synthetic Firebase identities, Supabase records
  and placeholder PNGs. Fixtures were removed with zero cleanup errors. Real Google
  popup/reCAPTCHA/SMS delivery is not demonstrated by these synthetic-token checks.
- No paid image calls, messages, purchases or invitations are part of these checks.
- Four official Auth-emulator protocol checks passed: Google/phone linking keeps
  the UID and both identities; phone sign-in returns the linked UID; a phone-only
  customer remains distinct; conflicting phone credentials do not merge accounts.
  The browser's actual popup/reCAPTCHA controls still need interactive verification.
- The real signed-in owner onboarding page was inspected in the embedded browser:
  management navigation, local platform-admin visibility, Google-linked status,
  phone-verification form and the preserved wallet balance were visible. No real
  phone code was sent and no operator shop was published during this check.
- Public hosting, actual HTTPS origins, Android/iPhone installation and two real
  shop pilot sessions remain operator/deployment steps. Checkout remains disabled.
  Custom domains, logo uploads, PDF export, push and in-app chat are outside this v1.
