# Wallet and launch plans

## Updated owner eligibility

Eligible users receive two credits on first verified sign-in with Google or
an email link. They receive three more after saving their full name, city,
and how they use Jewel Studio, and verifying their phone number. A business
name is required for uses other than personal. These requirements determine
profile completion. Profile pictures are optional.

Apply `016_profile_welcome_credits.sql` after 015 and
`017_complete_profile_welcome_credits.sql` after 016 before deploying the matching
backend and frontend. SQLite uses the new policy with its existing schema. Both
stores preserve balances and ledger history. Existing staged awards, including
the retired phone reward, count toward the new milestone totals even after they
are spent. Earlier lump-sum welcome grants already cover both milestones.
Keep `STUDIO_PHONE_VERIFICATION_ENABLED=0` until Firebase SMS billing and delivery
have been tested. Pilot users can use Image Studio with verified email alone.

### Earlier releases

Migration 009 moves the welcome grant to Image Studio and Wallet for users with
verified email and phone. [Current rules and rollout](PREMIUM_CATALOG.md).

The [business suite](BUSINESS_SUITE.md) and migration 005 replace automatic
wallet-view grants: new balances start at zero, and linked Google + verified
phone + shop onboarding grants 10 once per eligible account/phone. Existing
balances remain. Customers receive no image credits. The original wallet
verification below describes migration 004 before this eligibility change.

## Original wallet behavior (004)

- `/wallet` requires a verified Firebase account. Wallet appears immediately after
  Home in navigation, with the account's available balance when loaded.
- The first authenticated wallet request grants 10 welcome credits once per UID.
  Signing in again, refreshing, profile edits and migration reruns do not grant more.
  Existing accounts receive the same one-time grant when they first load a wallet.
- One new real image request reserves one credit, atomically with job creation.
  Identical idempotent retries do not spend again, including at zero balance.
  New real requests without credit return HTTP 402; no provider call is started.
- Completion spends the reservation. Failure or interrupted real-job recovery
  returns it exactly once. Stale workers cannot refund or finish another lease.
  Mock-only requests are free. Deleting a completed image does not refund credits.
- Uploads interrupted before activation keep the reservation until retried with
  the same idempotency key or failed by the abandoned-upload recovery (30 minutes).
  No historical request is charged retroactively.
- `/plans` is public. It reads prices from the backend; there is no payment or
  client credit-grant endpoint. Checkout is explicitly disabled.

| Plan | Listed price | Launch price | Credits |
| --- | ---: | ---: | ---: |
| Starter | ₹199 | ₹99 | 10 |
| Seller | ₹1,999 | ₹999 | 120 |
| Studio | ₹19,999 | ₹9,999 | 1,300 |

The page says “Limited-period offer · About 50% off” without an invented countdown
or deadline. These are planned launch prices, not active payment offers.

## Storage and setup

SQLite startup adds private wallet/ledger tables and job-accounting triggers.
For Supabase, apply `backend/supabase/migrations/004_wallet.sql` after 001-003.
This migration is additive and rerunnable. Row-level security is enabled and
public/browser-role grants are revoked. Only the backend service role can read
or mutate balances; API ownership always comes from the verified Firebase token.
Real request submission fails closed if the wallet RPC is missing.

Wallet entries are separate from image retention, so deleting an image never
reissues its credit or removes its financial activity. Account deletion needs
an explicit operator process for wallet records; image deletion does not delete
the account. Credits are image allowances, not withdrawable cash.

## Verification on 2026-11-23

- Production frontend build and all 74 isolated backend tests passed.
- SQLite checks cover simultaneous grants/debits, exhaustion, retry, stale-token
  handling, refunds, mock mode, restart persistence and completed-image deletion.
- Real isolated PostgreSQL checks passed for migrations 001-004, idempotency,
  credits, refunds, completion/deletion and browser-role permissions.
- The operator applied SQL 004. Eleven live checks passed using two disposable
  Firebase accounts and unactivated synthetic job reservations in Supabase.
  Concurrent requests stopped at ten credits, retries did not recharge, and
  failures refunded once. Fixtures were removed with zero cleanup errors.
- No paid image calls or payments were made. Browser accessibility confirmed the
  Wallet/Plans navigation, but interaction/screenshot verification was blocked by
  unavailable input geometry. Desktop/phone layout still needs a manual check.

## Before enabling purchases

Configure a payment provider and settle taxes, refund terms and offer dates.
Create orders with server-owned plan IDs/prices, verify signed payment events,
and credit once per verified payment ID in a database transaction. Never credit
from a browser success callback. Test replay, failure and refund handling before
turning checkout on. Until then, purchase buttons must remain disabled.
