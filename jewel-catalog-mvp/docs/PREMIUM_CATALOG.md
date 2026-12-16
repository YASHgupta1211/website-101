# Image Studio and Premium Catalog

Image Studio is available independently of shop setup. New users verify email
and phone on the same Firebase UID and explicitly claim ten welcome credits
from Studio or Wallet. Existing shop owners and legacy studio accounts keep
their access and balances. The backend grants the bonus only once per account
and prevents another account from claiming it using the same verified number.
Phone-first users copy their email verification link into the tab that requested
it. Verify delivery and both linking orders on the target Firebase project.

Shopkeepers can set up a private catalog with verified email, verified phone
and shop contact consent. They can edit and preview drafts. Active Premium
Catalog access unlocks public publishing, links and QR codes. Catalog entries
use the shopkeeper's completed Jewel Studio images. Image credits are separate
from premium access. The pilot uses manually assigned expiry dates. Checkout
and subscription pricing are deferred.

## Rollout and operator access

1. Apply Supabase migration 009 after 001–008. It creates the private entitlement
   table and replaces the shop onboarding RPC. Coordinate the migration and API
   deployment in one maintenance window because the prior onboarding RPC loses
   service-role access. SQLite initializes the equivalent table on startup.
2. Before reopening traffic, purge public catalog responses from Redis, Nginx or
   the CDN if used, and allow up to 30 seconds for prior browser cache entries
   to expire. Existing shops have no automatic grant. Their content and URLs
   are preserved and become public again when premium is active and the shop
   and requested content are marked published.
3. Use the authenticated Supabase SQL editor as a database operator. Find the
   shop ID from its slug, then insert or extend an entitlement with a UTC
   expiry. For SQLite use equivalent insert/upsert on the selected local
   database, passing the shop ID and expiry as an integer Unix timestamp.

```sql
select id from public.shops where data::jsonb->>'slug' = '<shop slug>';

insert into public.shop_entitlements (shop_id, expires_at)
values ('<shop id>', extract(epoch from now() + interval '30 days')::bigint)
on conflict (shop_id) do update set expires_at = excluded.expires_at;

-- Revoke when needed:
delete from public.shop_entitlements where shop_id = '<shop id>';
```

Every public origin request checks the current entitlement before using cached
content. Cached responses cannot outlive the recorded expiry. For early manual
revocation, purge the downstream public catalog cache for the shop. Previously
cached browser responses can retain their existing freshness for up to 30
seconds. The owner can reload the Premium Catalog page to see a grant. Keep
service workers limited to the app shell.

Before letting customers use a shop link, confirm the active entitlement, the
public HTTPS web and API origins, and the shop's published flag. Scan the new QR
on a phone using a different network. Renew an expired pilot shop and confirm
it opens from the same link.

## Owner journey

The Premium landing page and the in-app step bar share one list of six steps
(`src/premiumJourney.ts`): Start Premium, Add your shop details, Add your
photos, Check your shop, Make it live, Share it. `ShopJourney` shows the steps
on the subscribe, shop details, My shop and Photos pages. My shop shows one
"What to do now" card with a single main button for the owner's next step. On
phones the shop menu collapses behind a "Shop menu" (☰) button. Owner-facing
text avoids technical words such as storefront, publish, draft and collection
(it says shop page, make live, hidden and group instead).

## Premium subscription (test mode only)

The Premium page's "Subscribe to Premium" button opens `/business/subscribe`.
`PREMIUM_SUBSCRIPTION_MODE` controls what happens there:

- `off` (default, and the production setting): the page says subscriptions open
  soon. Shop setup and Premium work as before, through manual
  `shop_entitlements` grants.
- `mock` (the `scripts/free_test.py` default): a new owner must start a free
  30-day test subscription before they can set up a shop. After starting it,
  the owner lands on shop setup and can publish without a manual grant. No
  payment is taken. The backend switches mock to `off` when
  `APP_ENV=production` or `DATA_BACKEND` is not `sqlite`, and
  `validate_deployment` refuses to start with that combination.

On the temporary Cloudflare link, `scripts/temporary_share.py --premium-test` turns the
test subscription on with Supabase by setting `PREMIUM_TEST_ON_TEMPORARY_SHARE=1`. That
flag is ignored and rejected on Render. The Premium page and subscribe page show the
signed-in account, with a "Use a different account" option.

Premium for a shop lasts until the later of its `shop_entitlements` row and its
owner's `owner_subscriptions` row. Shops created before a subscription was
required stay accessible. Migration 018 adds `owner_subscriptions` (private,
service role only). In `off` mode nothing reads it, so SQL 018 can be applied
before real payments exist. Real paid subscriptions (Razorpay and webhooks) are
not built.

The local backend suite and isolated PostgreSQL migration checker cover welcome
claims, prior balances, private drafts, and entitlement expiry and renewal.
The frontend build and prerender checks cover the updated routes and content.
Firebase provider delivery and a physical-phone QR check still need verification.
