# Customer shop landing page

The product has two connected workflows: a shop owner generates a jewellery
image in `/studio`, then publishes selected completed images into their own
catalog. Customers scan that shop's QR to browse `/shop/{slug}/` without signing
in. Mock generation still produces no image and cannot be published as a product.

## Customer experience

- A branded welcome uses the shop's name, colour, description and published
  catalog images. Empty shops show an honest coming-soon state.
- The hamburger menu lists the owner's categories and piece counts. Category
  cards link to `/shop/{slug}/?category=...#catalog`, including custom names such
  as `Rings & bands`. Only published products contribute images or categories.
- Category pages show a tile grid (two columns on phones, 3:4 images) with
  category, name, price, a heart toggle, search and sticky scrollable category
  chips. Existing collection links remain available.
- Favourites work without sign-in. Tapping a heart saves immediately in
  `localStorage` under `jewel-favourites:{slug}`, holding product IDs only (no
  names, numbers or tokens); blocked storage keeps them for the visit. IDs no
  longer published are ignored. The header heart shows the count and opens
  `?view=favourites`.
- Signing in stays optional: "Save favourites to your account" runs the existing
  phone verification, name and consent flow, then uploads device favourites and
  keeps the union with the account list. While signed in, hearts also call
  PUT/DELETE `/suite/customer/{slug}/favourites/{pid}`. A failed upload keeps the
  local favourite and offers Sync again; a failed removal restores the heart.
- Product pages show the full image, price and a bottom action bar on phones:
  Enquire on WhatsApp (a `wa.me` link to the shop's public `contact_phone`,
  prefilled with shop, product, price and link; hidden without a number), the
  heart, and Share (Web Share, then clipboard copy, then a selectable link).
  Callbacks still require verified phone and consent. Nothing is sent
  automatically; WhatsApp messages come from the customer's own app.
- Owner preview disables hearts, WhatsApp and share and never writes storage.
  Shared links show the generic page preview; per-product link previews are not
  implemented.
- The landing page shows 22K and/or 24K gold rates in INR per gram, as entered
  by that shop. A missing purity stays hidden. Missing rates invite customers to
  ask the shop. A past date displays the date and a not-updated-today message.
- The visit section displays the public address, opening hours and optional
  telephone number entered by the owner. Account verification contacts and
  customer leads are never automatically exposed.

## Owner workflow

1. Open **My shop** and complete the existing Google/phone onboarding if needed.
2. In **Your customer landing page**, enter the description, address, hours and
   optional public contact number with its country code.
3. Enter one or both gold rates and their date. **Use today's date (India)** is a
   shortcut. Update these manually each day, then choose **Save customer page**.
4. Clear a price to hide that purity, or clear both prices to remove the rate
   board's values. Future dates, non-positive/non-finite rates and more than two
   decimal places are rejected by the API.
5. Publish images from Catalog with their categories, then publish the shop.
   Use its existing link/QR controls. Renaming the shop keeps its stable URL,
   customer-page details and rates.

The backend route is authenticated PUT `/suite/owner/storefront`, scoped to the
current owner's shop. The optional `details` and `gold_rates` fields live inside
the existing shop JSON, compatible with SQLite and Supabase migration 005.
No additional database migration or external rate provider is required.

The date shown is the owner's rate date, compared against the day in
`Asia/Kolkata`. Saving unrelated details does not change an unchanged rate's
saved timestamp. Rates are shop quotations, not a verified or automatic market
feed; final jewellery pricing remains with the shop.

## Freshness, QR access and verification

Public catalog JSON, rates and images may now use browser/CDN/origin caching for
up to 30 seconds, including after edits or unpublishing, as explicitly authorized
by the owner. Origin caches invalidate on owner changes; private previews remain
no-store. The customer page refreshes on becoming visible and every minute while
visible. Failed network refreshes remove catalog content. The service worker
still caches shell assets only; browser HTTP caching is separate. See
[Caching](CACHING.md) for expiry budgets, database fallback and deployment rules.

QR codes use the existing canonical published shop URL. Copy/download stay
disabled for localhost, demo Auth, insecure origins or unpublished shops. For
scanning from another device, deploy the frontend and API with reachable HTTPS
origins as described in [public shop setup](PUBLIC_SHOP_SETUP.md). Local preview
does not prove that QR scanning on a customer's phone works.

Verification covered the production frontend build, 102 backend tests plus an
additional simulated-Supabase storefront check. New coverage includes owner
isolation, public contact separation, price/date validation, shop edits preserving
rates, and hidden categories. Browser checks at desktop and phone widths covered
the welcome/rate board, menu open/Escape/focus return, custom category links and
refresh, search, detail pages, phone/consent gating, owner saves, public price
refresh, older-rate labels, QR guards and preserved studio upload access. Local
screenshots were captured. Browser fixtures used fictional emulator accounts and
existing example images, with no paid generation or real messages. Real-device
QR scanning and hosted delivery remain deployment checks.
