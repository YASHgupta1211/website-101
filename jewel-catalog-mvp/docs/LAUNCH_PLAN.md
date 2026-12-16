# Preview launch plan

## Target

Launch an invited, free-hosted preview with mock generation. Firebase Hosting
serves the React frontend, Render Free runs FastAPI, Firebase handles sign-in,
and Supabase stores private data. The user selected this scope on 2026-11-21.
Real image calls, paid hosting, and WhatsApp production rollout are deferred.

For cohort size, participant tasks, feedback, incident handling, and exit criteria,
use the [website pilot run](WEBSITE_PILOT.md). The [Day 0 execution report](PILOT_RUN_2026-11-22.md) records current evidence and blockers.

## Execution status

| Stage | Deliverable | Status |
| --- | --- | --- |
| Data | Firebase identity and private Supabase data/files | Connected locally and migration verified |
| Cost controls | Per-user/global daily limits, cooldown, active-job limit, optional invited UIDs | SQL repair active; live daily-quota check passed; global quota verified in isolated PostgreSQL |
| Duplicate requests | Owner-scoped idempotency key with photo/preferences fingerprint | Implemented in API and frontend |
| Reliability | Persistent claims, heartbeat, expired leases, bounded retries | Local process restart recovered a cloud-persisted mock request; lease checks passed in PostgreSQL |
| Data lifecycle | Creations stay saved until deletion, with owner checks and retryable private-file cleanup | Restart API and cleanup workers together so an older process cannot apply the previous automatic expiry policy |
| Privacy | `/privacy` notice describing actual preview behavior | Implemented; operator identity/contact still needed for wider launch |
| Frontend hosting | Firebase SPA rewrites and response headers | Configured; public deployment pending account access/backend URL |
| Backend hosting | Non-root Dockerfile and free Render Blueprint | Docker build and isolated container smoke checks passed; deployment pending |
| Verification | Backend suite, frontend build, live API checks | 58 backend tests, frontend build, 32 live checks and restart check passed; browser checks pending |
| Public checks | HTTPS, deployed sign-in, CORS, account isolation, mock job, delete/reload | Pending deployed URLs |

## Deploy in order

1. Run migrations 001 and 002 for a new environment. Existing environments that
   ran the original SQL 002 must run `backend/supabase/migrations/003_fix_job_clock.sql`
   in the Supabase SQL Editor. It is additive and rerunnable. Keep the current server
   running until it succeeds, then restart with the updated code.
2. Connect Render account access, or deploy through its dashboard. Existing Firebase
   credentials provide Hosting access. The prepared source is pushed to GitHub.
3. In Render, create a Blueprint from repository-root `render.yaml`. It selects
   `plan: free`, one web service, Supabase, and `GENERATION_MODE=mock`.
4. Set the prompted environment variables. Add the existing Firebase Admin JSON
   as a secret file named `firebase-admin.json`; the configured runtime path is
   `/etc/secrets/firebase-admin.json`. Do not commit or put it in the image.
5. Set `ALLOWED_ORIGINS` to the exact Firebase Hosting HTTPS origins. For the
   configured project these are `https://jewel-studio-2d0d7.web.app` and
   `https://jewel-studio-2d0d7.firebaseapp.com`. Include a custom domain only after
   it is actually configured. Set `PILOT_ALLOWED_UIDS` to invited Firebase UIDs.
6. After Render is healthy, set frontend `VITE_API_URL` to its actual HTTPS URL.
   Build the frontend with the existing Firebase web identifiers and no emulator
   configuration. From `jewel-catalog-mvp/`, run `npm.cmd run build`, then
   `npm.cmd exec --yes --package firebase-tools -- firebase deploy --only hosting --project jewel-studio-2d0d7`.
7. Add the deployed hostname to Firebase Authentication's authorized domains.
   Test Google and email-link completion at the deployed origin. Use Firebase
   test phone numbers while SMS spending is deferred.
8. Complete the public checks below before inviting another account.

## Public verification

- `/`, `/signin`, `/studio`, and `/privacy` work on direct navigation and refresh.
- Unsigned users see sign-in for the dashboard, and private APIs return 401.
- Two real accounts have separate profile/history/image access; another account
  receives 404 for a known foreign job ID.
- A confirmed upload completes as `mock_completed` and offers no image download.
- Retrying the same request key produces one job, and changing its content returns
  409. Quota/cooldown responses show readable messages.
- A queued mock job is processed after a backend restart. Expired worker claims
  recover; a stale worker cannot change its successor's job state.
- Deleting a terminal request removes it from account access immediately and
  private-file cleanup finishes on a running service.
- Check desktop/phone layouts and verify CORS on the actual public origin.

## Operations and budget

Defaults are 5 new requests per user per UTC day, 50 globally per UTC day, one
active request per user, and 15 seconds between new requests. Daily counts include
failed/deleted accepted submissions. Retries using the same idempotency key do
not reserve another job or consume another request quota. Quotas are request
limits; they do not measure provider dollars.

Render Free sleeps after inactivity. Recovery and private-file cleanup run when the service
is active; free hosting has cold starts and does not guarantee continuous
processing. The database stays authoritative across restarts. Requests without
a completed upload expire after 30 minutes. Mock jobs get at most three attempts.
Interrupted real jobs fail for operator review instead of automatically repeating
a potentially billed provider call. Provider SDK retries are disabled.

Use Render logs for sanitized job failures and `/health` for availability. Review
Supabase usage and export database backups before upgrades. Keep pre-migration
local backups private and define a manual deletion schedule; the application does
not erase those copies automatically. Cloud backup coverage depends on the chosen
Supabase plan. Customer data is excluded from the container and Git.

## Later activation

Before real image generation, approve a provider testing budget, configure a
provider-side spending limit, evaluate actual product fidelity and latency, and
keep account quotas enforced. Review the active image model and its current cost.
Set `GENERATION_MODE=real` deliberately only after those checks. Add the business
operator/support contact and decide backup retention before a wider public launch.
Production WhatsApp media, state handling, and delivery are a subsequent release.

## Daily quota update

At the operator's request, daily user/global request quotas now default to 0
(disabled), including the local environment and Render Blueprint. Positive values
restore a cap. Existing Supabase functions accept NULL quota arguments to bypass
these checks without a migration. The 15-second cooldown, one-active-request limit
and duplicate protection remain. Hosting configuration must be deployed separately;
OpenAI provider limits and billing still apply.
