# Current Implementation Context

Updated: 16 December 2026 (India time), on branch `main`. The latest
session is summarised first. Older sections below are earlier history.

Read [AGENTS.md](AGENTS.md) for development rules and
[ARCHITECTURE.md](ARCHITECTURE.md) for system design. Paths below are relative to
`jewel-catalog-mvp/` unless stated otherwise.

## Working setup (16 December 2026)

Development now also happens on a second computer, the work computer. See "Two computers" in [AGENTS.md](AGENTS.md).
- **Work computer:** code changes only. It has no `.env` files and no live access, and nothing is run or tested there.
- **Personal computer:** all testing happens there.

On 16 December 2026 the work computer pulled `main` at `c30cb9d` (`launch-prep` already merged).
- It installed the dependencies.
- It confirmed that all 236 backend tests, `npm run build` and `check:content` pass.

The "Resuming" runtime named below exists only on the personal computer.

## Handoff: image prompt upgrade (16 December 2026, work computer)

Built on the work computer. **No real image has been made with it.** Full description:
[docs/IMAGE_PROMPT.md](jewel-catalog-mvp/docs/IMAGE_PROMPT.md).

The owner's goal: professional, studio-level images every time. Through `/clarify` the owner chose:
- the photo check describes the piece;
- quality becomes a setting and images are never enlarged;
- "premium and safe" random picks;
- professional retouching that keeps intentional finishes.

**Cost estimate given to the owner (unverified, from a third-party token formula):** a Catalogue
image at `high` goes from about $0.058 to about $0.065. Expect about $0.103 at `xhigh` and about
$0.212 at `max`. Customers still pay 1 credit per image.

Changes:
- **Photo check (`recognition.py`):**
  - The same single vision call now also returns `profile` (`PieceProfile`: metal, finishes,
    stones, style, scale, shown as, items to remove), from fixed lists in a strict schema.
  - The features text is now asked to describe what must be reproduced, with counts only when
    certain.
  - The description is saved in the existing `photo_check` text, so there is no migration.
- **Worker:** passes the description to the brief as server-side `piece_profile`. Clients can't
  send it, because `CatalogPreferences` forbids extra fields.
- **Prompt (`prompt_builder.py`):**
  - It opens by naming the result.
  - PRODUCT gains:
    - framing closer instead of enlarging;
    - pair, set and stack rules;
    - "the image wins" over the observed-features note;
    - take only the piece and remove the clutter;
    - the catalogue retouch standard, which keeps oxidised, antique, matte and hammered finishes.
  - A new MATERIALS AND CAMERA section:
    - light lines only for the piece's metal and stones, or one general line without a
      description;
    - a background-contrast line;
    - the camera: macro look and focus-stacked sharpness for product shots; 85, 105 or 135mm at
      f/5.6 for worn shots;
    - gravity and contact per jewellery type.
  - MODEL gains a styling rule for each wearing site.
  - FINISH lists common AI mistakes.
  - Surprise me gets the same standard.
  - Removed picks: mid-laugh, closed eyes, the 50mm lens and the hard spotlight (rewritten).
  - Picks skipped by material: hard light for pearls, polki, kundan, enamel and cabochons; dark
    light and Midnight for oxidised silver; open warm sand for gold.
  - Open outfits are narrowed by the piece's style within the shot style.
- **Image request (`image_generation.py`, `preferences.py`):**
  - Generation canvases are now at or above the export size: Catalogue 1152×1536, Post 1152²,
    Lookbook 2048×1152, Story 1152×2048. Images are only ever shrunk.
  - New `IMAGE_QUALITY` setting (default `high`), checked in `validate_deployment`.
  - The timeout is 150 seconds, 240 for xhigh and 300 for max (it was 90).
  - Each real image logs one `jewel.image_usage` line: job ID, model, quality, size, token
    counts and an estimated dollar cost for gpt-image-2.5 models. It never includes the prompt or
    seller details.
- **Scripts:** new free `scripts/preview_prompts.py`, with five sample pieces and no network.
  `free_test.py --real-images` now passes `IMAGE_QUALITY`.
- **Docs and tests:**
  - Updated `docs/IMAGE_PROMPT.md`, `docs/FREE_TESTING.md`, `.env.example` and `AGENTS.md`.
  - The word caps rose from 260/390 to 430/580 for product and worn briefs, and to 560 for
    Surprise me. Today's briefs run about 417, 567 and 552 words without a description, and 380–620
    words with one.
  - New tests are in `test_prompt_variety.py` (`PieceAwareBriefTests`) and
    `test_studio_exports.py`. The 260-word cap in `test_catalog_flow.py` now matches 430.

Fixes from `/code-review` (same day, before any commit):
- **Accuracy:** the gravity lines no longer imply a stack of bangles, dangling earrings or a
  collarbone-length necklace. A set line appears only for the Jewellery Set type.
- **Cleanup and retouch:** the cleanup line keeps the model's own hands in worn shots. The retouch
  always keeps intentional finishes, including the patina a temple, antique or oxidised piece
  implies.
- **Photo check text:** it puts the attachment first and is saved up to 1,000 characters, cut at
  a word boundary (it was 800, cut mid-word).
- **Priorities and filters:**
  - The opening says MATERIALS AND CAMERA works within the customer's choices.
  - The contrast line appears only for picked settings with visible metal.
  - The light filters use named constants, not list positions.
  - Dark and sand filters work on individual sets.
- **Camera, cost log and doc:** Macro has its own camera line. The cost estimate covers exact
  model names only. The doc says how mock briefs differ from real ones.

Verification on the work computer:
- All 260 backend tests pass.
- The photo-check schema converts to OpenAI's strict format offline.
- The preview script runs.

**Not verified:**
- Image quality.
- Real token counts and cost.
- Whether the provider accepts the larger sizes. The size rules for gpt-image-2.5 aren't fully
  documented.
- How often the vision model describes the piece correctly.

**Next on the personal computer:** Part B of
[PERSONAL_COMPUTER_STEPS.md](PERSONAL_COMPUTER_STEPS.md):
1. Read the previews.
2. Make 15 real images (5 kinds of piece × 3 looks) and check them.
3. Read the token lines and the saved descriptions.
4. Compare xhigh, max and `gpt-image-2.6-sunburst`.
5. Report back.

## Handoff: WhatsApp image requests (16 December 2026, work computer)

Built on the work computer. It has **not** been run against Meta, Firebase or Supabase. Full
guide: [docs/WHATSAPP.md](jewel-catalog-mvp/docs/WHATSAPP.md).

What the owner agreed (via `/clarify`):
- **Provider:** the Meta Cloud API.
- **Accounts:** one account per phone number, created on the first WhatsApp message. It gets 2
  welcome credits, and the bot tells the seller to complete their profile on the website for 3
  more.
- **Questions:** a short guided flow (piece, shot, worn or product follow-ups, size), with
  Surprise me.
- **Requests:** one image per request, 1 credit.
- **Results:** sent as a full-quality PNG **document** (no WhatsApp compression), with a history
  link.

Changes:
- **Backend:**
  - new `app/whatsapp_bot.py`, `app/whatsapp_store.py`, `app/whatsapp_accounts.py`,
    `app/services/whatsapp_conversation.py` and `app/services/whatsapp_api.py`;
  - the webhook handles messages in the background, and a delivery loop runs inline (Celery
    task `jewel.whatsapp_deliver`);
  - phone-number welcome claims added in `wallet.py` and `persistence.py`;
  - website access for WhatsApp accounts in `suite.py` and `main.py`;
  - a startup check that the WhatsApp settings are complete, in `job_policy.py`.
- **Database:** new `supabase/migrations/019_whatsapp_accounts.sql`, with the same tables in
  SQLite. Existing email claims now also count WhatsApp awards, so no account gets both.
- **Website:** phone sign-ins can claim welcome credits (`AuthContext.tsx`), and the wallet shows
  "WhatsApp welcome" entries.
- **Settings:** `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` added to
  `backend/.env.example`. The bot stays off while they are empty.
- **Tests:**
  - `tests/test_whatsapp_flow.py` (11 tests, fake Meta connection);
  - `tests/check_postgres_whatsapp.mjs` (PGlite, **not run**: PGlite isn't installed on the
    work computer);
  - one existing test updated for the new `whatsapp` milestone field.

Verification on the work computer:
- All 247 backend tests pass on a clean full run.
- `test_launch_policy`'s 10-upload timing test is load-sensitive. It timed out once while the
  website build ran at the same time, and once more when run alone.
- `npm run build` and `check:content` pass.

**Next on the personal computer:** the step-by-step checklist
[PERSONAL_COMPUTER_STEPS.md](PERSONAL_COMPUTER_STEPS.md). Ask Claude to "Follow
PERSONAL_COMPUTER_STEPS.md". `scripts/temporary_share.py` gained `--whatsapp`, which keeps the
Meta settings, checks SQL 019 and prints the webhook address. Without it, the share link and
`free_test.py` clear all four WhatsApp settings. In short:
1. Run the PGlite checker.
2. Apply SQL 019.
3. Set up the Meta app with its test number, and start a share link.
4. Message the bot. Try a product request, a worn request and Surprise me, plus change, cancel
   and new, a failure, and the no-credits message.
5. Make one deliberate real image and check that the PNG file arrives at full size.
6. Sign in on the website with the same number, and check that completing the profile adds 3
   credits.

## Handoff: latest work (15 December 2026)

Committed as `e9bc004` on `launch-prep` and pushed to origin, together with `e3c7a30`. It is not merged to `main`.

The work was verified locally only, with mock images, SQLite and the Auth emulator. Nothing has been deployed.
- All 236 backend tests pass.
- `npm run build` and `check:content` pass.
- Headless Chrome checks passed at widths from 320 to 1280px.

Studio (`src/ProductStudio.tsx`, `StudioTiles.tsx`, `GenerationQuestions.tsx`, `StudioPage.tsx`):
- **Optional choices:** Background, Model age (20-30, 30-40, 40+) and Skin tone start empty, and a second click clears them. When they are empty, the prompt chooses them per image. Background sits above Photo size.
- **Guided steps:** the studio never says "required". Review points the customer to the missing step: photo, then jewellery type, then shots. Once a shot is picked, at least one stays selected.
- **Extra wishes:** regional outfit ideas (Kerala, Tamil, Marathi, Bengali, Gujarati, Punjabi) show when any picked shot has a model, and apply only to those shots. Free text is limited to 100 characters, also on the server. The dialog has no help text, and its placeholder is a faded "e.g." hint.
- **Surprise me:** see Latest Session below.
- **Header:** a compact row with an icon-only hamburger dropdown (Create image, Recent creations, Failed requests) and "Hi, {name}".

Creation history (`src/HistoryList.tsx`, `StudioPage.tsx`; `GET /jobs/history?view=failed|creations` in `main.py`, `persistence.py` and `supabase_backend.py`):
- Recent creations shows one card per uploaded photo: jewellery type, date and time, image count, and its shots inside.
- Failed images moved to a new page, `/studio/failed`, which shows the reason for each. The server filters by view, and there is no schema change.
- On mouse and trackpad devices, hovering over a shot (or keyboard focus) shows a small preview: the created image, or the original photo labelled as such. Touch devices get no preview.

Uploads: WebP is accepted quietly for studio, profile and shop photos, and is converted to PNG like the others. Customer-facing text still says JPG or PNG.

Local development:
- **Automatic sign-in:** the dev site signs in automatically with a fixed emulator account (`local-dev-owner`). This is dev-only and stripped from production builds. `--sign-in` turns it off. See `docs/FREE_TESTING.md`.
- **Resuming:** run `backend/.venv/Scripts/python.exe scripts/free_test.py --resume backend/backups/free-test-runtime/run-1797305983982936000` (web http://localhost:5174, API 8001).
  - Restart it after backend changes.
  - The server allows one request per account every 15 seconds.
- **Test data:** that runtime holds many test "Bangles" creations from checks. Some were marked failed, or Ready with a placeholder image, by local fixtures.

Next steps:
1. Merge `launch-prep` into `main` when the owner approves.
2. The owner runs real images, including Surprise me concepts, and gives feedback.
3. Work through the Pending list below.

## Latest Session (12-15 December 2026)

Done and committed on `launch-prep`, after `0a6c9c6`:

- **Image prompt rework:**
  - `backend/app/services/prompt_builder.py` now builds one compact brief in priority order: exact product, then customer choices, then varied art direction, then model rules, then finish.
  - The worker seeds the variation with the job ID, so every image gets its own light, pose, gaze, look and composition. Clients cannot set the seed.
  - Backgrounds and outfits map to concrete scenes and garments. Rings go on the ring finger.
  - Surprise me (committed in `e9bc004`) is now its own mode: the seller gives only the jewellery type and photo size, and gets one image. The existing photo check also writes a concept for the piece; mock runs fall back to letting the image model decide. Extra wishes now offer only regional outfit ideas (Kerala, Tamil, Marathi, Bengali, Gujarati, Punjabi) plus free text.
  - Wish texts are in `services/preferences.py`. See `docs/IMAGE_PROMPT.md`.
- **Upload orientation:** `services/uploads.py` applies the EXIF orientation flag, because WhatsApp photos arrive sideways. Tested in `tests/test_upload_orientation.py`.
- **Home page** (`src/App.tsx`, `homeShowcase.ts`, `SiteChrome.tsx`, `styles.css`):
  - hero "Your jewellery. Studio look." with 8 slides, one per jewellery type;
  - new How it works copy;
  - the nav underline follows the scrolled section;
  - a "Sample creations by our customers" gallery with one merged ring card;
  - a "One photo. Many looks." payal section: a raw upload, three AI looks and an extra-wishes callout.
  - Image provenance is in `public/images/README.md`.
- **Build fix:** prerendering loads React through Vite (`scripts/prerender-react.ts`). This fixed intermittent `useEffect` null errors.
- **Local launcher:** `scripts/free_test.py` gained a `--web-port` option.

Verification:

- 223 backend tests pass, including the new `tests/test_prompt_variety.py`.
- `npm run build` and `check:content` passed after the home-page work.
- Headless browser checks covered widths from 320 to 1280px.
- Real image quality with the new prompt has not been judged yet. The owner tests it.

Working rules agreed:

- Claude never makes billed image calls. The owner alone creates real images.
- Local checks use `backend/.venv/Scripts/python.exe scripts/free_test.py --web-port 5173`, which runs mock generation with SQLite and the Auth emulator.
- A public test link uses `scripts/temporary_share.py --real-images --premium-test`. It runs with live Supabase and real Firebase sign-in. Images are billed only when the owner generates them, and Premium test subscriptions are free. Nothing is running now; start it again when needed.

Pending:

1. **Live Supabase:** the 14 December real-image share start passed the launcher's table checks for 008-011 and 018. Still to do: apply 013 and confirm 012-017.
2. Remove the live `local-test-owner` test rows.
3. Optional: set up Firebase test phone numbers or the Blaze plan for phone sign-in.
4. The Examples gallery's bridal-ring "after" image, from Gemini, carries a JEWEL STUDIO badge. Replace it or confirm it is acceptable.
5. The owner evaluates real images made with the new prompt. Tune the lists in `prompt_builder.py` from that feedback.
6. Done 15 December 2026: removed the unused `silver-payal*` and `showcase-2*` home-showcase assets.
7. `.agents/` (local agent skills) is intentionally left uncommitted.

## Current Implementation Status

- Firebase Google, email-link and phone flows, owner-scoped profiles/history,
  private images and account recovery are implemented. Production provider
  delivery remains a separate verification step.
- `/studio` defaults to bulk generation and retains Single image. Bulk supports
  10 photos and four output types per photo: product, close-up, female model and
  male model. Per-output choices, review, atomic credit reservations, durable
  source activation, tracking and incomplete-upload cancellation are implemented.
- Completed images can be downloaded or added to a shop with a category and
  optional price. Owner preview supports drafts; catalog editing supports drag
  picks, accessible reordering and confirmed removal without deleting generations.
- Shop onboarding, private customer leads, favourites/callbacks, admin access,
  categorized public storefronts and shop-specific PWA manifests are implemented.
  Shop details and dated gold rates are entered by the owner, not fetched live.
- Public navigation, prerendered About/Learn content, global error recovery,
  bounded public caching, database indexes and optional Celery execution are
  implemented. The video section has no published videos.
- The signed-in profile dialog is positioned beneath the profile icon and aligned
  to its right edge. Its panel stays within desktop and mobile viewports, scrolls
  internally on short screens, and retains outside-click, Escape and focus-return
  behavior.
- Wallets charge one credit per real output and refund failed reservations once.
  New welcome credits require Google plus linked verified phone and consent.
  Plans are prepared; checkout is disabled.
- WhatsApp webhook verification/signatures exist. Live conversation handling,
  media retrieval and result delivery are not implemented.
- No permanent public deployment is confirmed. A temporary Cloudflare HTTPS
  tunnel now serves the built website and API from this computer with isolated
  signed demo sessions and mock generation. See Temporary Public Demo below.

## Important Technical Decisions

- Firebase remains the identity provider; application data uses SQLite or private
  Supabase. Cloud failures never silently switch to local storage.
- Mock generation is the default. The isolated local launcher was deliberately
  run with live images; real calls are billed while emulator phone codes are free.
  Never expose emulator authentication publicly or copy its identities into production.
- Job state, ownership, credits and recovery live in the database. Inline execution
  remains the default. Celery is optional; interrupted real attempts are never
  automatically replayed. Bulk confirmation includes the expected generation mode
  to prevent an outdated free quote becoming a paid request.
- Daily quotas are disabled (`0`); cooldown, grouped active-request limits,
  idempotency and credit accounting remain enabled. Bulk limits count outputs for
  quotas and batches for active-request checks.
- Public catalog caching permits at most 30 seconds of stale content, including
  after unpublishing. Private data stays no-store; the PWA worker is shell-only.
- Copy-link and QR actions share a canonical backend URL and require public HTTPS
  web/API origins, non-emulator authentication and published shop/collection state.

## Recent Changes and Relevant Files

| Files or groups | Purpose |
| --- | --- |
| `src/BulkGenerationForm.tsx`, `GenerationQuestions.tsx`, `generationTypes.ts`, `App.tsx` | Per-photo/output briefs, confirmation, group tracking and retained single flow |
| `backend/app/routers/batches.py`, `services/uploads.py`, `services/preferences.py` | Batch APIs, shared normalization and output validation |
| `backend/app/persistence.py`, `supabase_backend.py`, `database_indexes.py`; SQL `006`/`007` | Indexed queries, grouped limits and atomic batch reservation/activation/cancellation |
| `backend/app/job_dispatch.py`, `celery_app.py`; root `compose.yaml` | Optional broker notifications, worker/Beat execution and isolated Linux stack |
| `backend/app/public_cache.py`, `routers/suite.py`; root `deploy/nginx.conf` | Public caching, invalidation and allowlisted edge paths |
| `src/BusinessPage.tsx`, `CatalogBoard.tsx`, `AddToShop.tsx`, `Storefront.tsx` | Catalog editing, generation-to-shop publication and private/customer previews |
| `src/AccountAccessNotice.tsx`, `errorRecovery.ts`, `RecoveryPage.tsx`, `GlobalErrorBoundary.tsx`, `main.tsx` | Session-preserving retries and independent exception recovery |
| `src/MarketingPages.tsx`, `src/content/`, `scripts/build-content.mjs`, `check-content.mjs`, `firebase.json` | Prerendered content, hydration and metadata checks |
| `backend/tests/` and feature documents in `docs/` | Regression coverage, local PostgreSQL checkers and deployment/verification records |

These are committed implementation changes in the reviewed baseline, not a list
of currently uncommitted application edits. This handoff adds the two root documents.

## Pending Tasks and Unresolved Issues

Update on 1 December 2026: the user confirmed migrations 006 and 007 are applied
to live Supabase. The provider queue implementation adds migration 008, locally
verified only; see `jewel-catalog-mvp/docs/PROVIDER_QUEUE.md`. Earlier pending
006/007 entries below are historical. No live schema was changed by this update.

1. **Cloud schema:** migrations 001–005 were previously reported applied and
   verified. SQL `006_query_indexes.sql` and `007_bulk_generation.sql` are locally
   verified only; live application is not confirmed. Supabase bulk operations need
   007. Confirm cloud state before enabling the updated API/workers there.
2. **Permanent public access:** deploy both HTTPS services, configure real origins/CORS,
   Firebase authorized domains and `VITE_SITE_URL`. Firebase CLI previously required
   reauthentication. Replace old localhost QR images after deployment.
3. **External verification:** real Google/email/SMS delivery, Android/iPhone
   installation, hosted upload limits and end-to-end catalog publication need checks.
   Paid image quality/fidelity and billing need deliberate evaluation.
4. **Optional infrastructure:** actual Redis transport, Docker/worker/Beat recovery,
   Nginx cache behavior and hosted CDN operation remain unverified. Do not infer
   worker health from `/health` alone.
5. **Deferred product work:** payment integration, actual product videos and live
   WhatsApp delivery. Public indexing/Search Console verification is also pending.

No newly reproduced application defect was established during this documentation
review. The known cross-device sharing problem is an undeployed local setup;
the UI now explains it and blocks unusable customer QR downloads. Older dialog,
preview and drag/drop fixes are implemented, not current open bugs.

## Verification and Local Resume

`docs/BULK_GENERATION.md` records 151 passing backend tests, the production build,
isolated PostgreSQL checks through SQL 007 and emulator browser checks on
25 November. These are recorded results, not tests rerun for this documentation
update. No paid API call or cloud migration was made during this review.

The most recent local launch used website `http://localhost:5174/`, API port 8001,
Auth emulator 9099 and inline execution with Redis disabled. Saved demo data is
under `backend/backups/free-test-runtime/run-1795457207803505000/` and is ignored
by Git. Resume that directory with `scripts/free_test.py --resume`; add
`--real-images` only when billed image generation is intended. Check service
availability before using the links; processes do not survive every shutdown.

## Next Implementation Steps

1. Prioritize public beta readiness; confirm cloud migration status and account
   access before making deployment changes.
2. Back up cloud data, apply pending 006 then 007 during a suitable maintenance
   window, and deploy compatible API/workers together. Index builds can block writes.
3. Follow `docs/PUBLIC_SHOP_SETUP.md`, including current bulk migration requirements,
   publish a test shop and verify a newly generated QR over mobile data.
4. Exercise the complete signed-in bulk-to-catalog flow and two-account isolation;
   run the backend suite, `npm.cmd run build` and `npm.cmd run check:content` after
   implementation changes. Use fake provider output for routine checks.
5. Record observed results here, separating implemented behavior, local verification
   and externally deployed services. Inspect only files relevant to the selected task.

## Temporary Public Demo ? 26 November

- Active at verification: `https://fireplace-voluntary-delaware-snowboard.trycloudflare.com`.
  This temporary address expires when the tunnel stops. Replace older links.
- Start from the app directory with
  `backend/.venv/Scripts/python.exe scripts/temporary_share.py --demo`.
  The built website runs on loopback 8787, API on 8002, with one HTTPS tunnel.
  Firebase authorized-domain setup and public health checks are automatic.
- **Try demo** signs visitors in using real Firebase custom tokens, without
  Google, email or phone input. Signed claims require a per-run scope, two-hour
  expiry and a synthetic UID. Normal APIs reject demo tokens; demo APIs reject
  regular accounts. Issuance is capped at 30 sessions per API process.
- Demo application data/files are isolated in ignored
  `backend/backups/temporary-share/demo-data/`, never the configured Supabase.
  Each visitor gets a separate draft shop, 10 noncash demo credits and a labelled
  imported website sample. No admin access, SMS, provider key or payments.
  Existing real account/data and saved `.env` settings are unchanged.
- New uploads remain mock jobs and finish `mock_completed` without a generated
  image. The imported completed sample supports preview, download, Add to my
  shop app, categories, publication and sharing. Demo customer favourites and
  callback actions create only local test records, without phone or outbound calls.
- Mobile changes: expandable navigation, stacked studio/auth/catalog forms,
  readable inputs, wrapping actions, bounded dialogs and full-width image views.
  The separately prerendered marketing navigation remains visible on phones.
- Relevant new/changed files: `scripts/temporary_share.py` (launch/routing),
  `backend/app/shared_demo.py` (bounded sessions/sample workspaces), `auth.py`,
  `job_policy.py`, `main.py`, `routers/suite.py` (demo validation and scoped gates),
  `AuthPage.tsx`, `AuthContext.tsx`, `firebase.ts` (demo sign-in), `SiteChrome.tsx`,
  `styles.css` (phone UI), `BusinessPage.tsx`, `PhoneVerification.tsx`,
  `Storefront.tsx`, `WalletPage.tsx` (explicit demo controls and labels),
  `backend/tests/test_shared_demo.py` (9 security/isolation tests).
- Verification: all 160 backend tests passed after `uv sync --frozen` installed
  previously missing locked Celery/Redis dependencies. Build and content checks
  passed. Headless browser checks at 320/390/768/1280px found no document overflow;
  390px public demo sign-in opened the studio with sample history and no alerts.
  API checks confirmed signed demo login, wallet/profile/history, sample PNG,
  catalog/category publication, share link, favourites and callback records.
  Final public upload returned 202 and finished `mock_completed`; unsigned jobs
  returned 401. No paid image calls, SMS or cloud schema migrations were made.
- Test logs/screenshots and connector are ignored under
  `backend/backups/temporary-share/`. See `docs/TEMPORARY_SHARING.md`.
- Remaining: physical-device checks, real image quality evaluation and permanent
  hosting. Temporary Cloudflare tunnels can disconnect; keep the computer awake
  and online. Normal API shutdown attempts synthetic Firebase identity cleanup;
  forced process termination may require manual removal of synthetic demo users
  and expired authorized domains. Demo data is retained locally until removed.
