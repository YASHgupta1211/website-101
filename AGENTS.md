# Repository Guidelines

Jewel Studio turns a seller's jewellery photo and chosen shot styles into catalog
images. Finished images can be published to the seller's customer shop. This is a
client delivery; jewellery accuracy is the priority. The app lives in `jewel-catalog-mvp/`.

**Full rules and feature history:** `jewel-catalog-mvp/docs/AGENT_REFERENCE.md`
(the complete previous AGENTS.md). Read its relevant section before changing a
feature. Status: `CONTEXT.md`. Design: `ARCHITECTURE.md`. Feature details:
`jewel-catalog-mvp/docs/*.md`.

## Two computers: develop here, test on the personal computer

The project is worked on from two Windows computers that share this GitHub repository.
- **Work computer** (Windows user `y.z.gupta`, folder `Desktop\website-101`): development only.
  - Edit code and docs, and commit and push when the owner asks.
  - Leave the machine's setup as it is: do not copy or create `.env` / `backend/.env`, add secrets, or change installed tools.
  - Do not start the app, the free-test launcher, temporary share links, browser checks or anything that touches live Supabase/Firebase.
  - Offline compile checks (`npm run build`, backend unit tests) are allowed. They use no secrets and make no paid calls.
- **Personal computer:** has the `.env` files and the local test runtimes. All running, manual testing and live checks happen there.

When work ends on the work computer, update the handoff in `CONTEXT.md`. Say what changed and what still needs testing on the personal computer. Never describe untested changes as verified.

Pending personal-computer tasks are listed step by step in `PERSONAL_COMPUTER_STEPS.md` at the repository root. On the personal computer, start there when asked what to do next. Update or delete it once its steps pass.

The project skill `/clarify` (`.claude/skills/clarify/SKILL.md`) asks the owner short questions before a vague or risky task starts. It is committed, so both computers have it.

## Commands

- Frontend (`jewel-catalog-mvp/`): `npm ci`, `npm run dev`, `npm run build`,
  `npm run check:content`. Use `npm.cmd` if PowerShell blocks `npm.ps1`.
- Backend (`jewel-catalog-mvp/backend/`): `uv sync`;
  `uv run uvicorn app.main:app --reload`;
  `uv run python -B -m unittest discover -s tests -v` (200 tests, about 3 minutes, no paid calls).
- Safe local run: `backend/.venv/Scripts/python.exe scripts/free_test.py` from
  `jewel-catalog-mvp/` (web 5174, API 8001, Auth emulator 9099, SQLite, mock images).
  Do not start the backend with `backend/.env` for checks: it uses real billed
  generation and live Supabase.

## Non-negotiable rules

Money and generation:
- Keep mock generation for routine checks; never make paid image calls unless real generation is deliberately requested.
- Credits: atomic reservation, one spend or refund, nonnegative balances, preserved ledger history. Never credit from a client callback or add a fake purchase endpoint. Checkout stays disabled until the user approves.
- Never automatically replay a potentially billed real attempt.
- Never silently fall back from Supabase to SQLite.

Security and privacy:
- Every private query enforces `owner_id` or shop scope; return 404 for other users' records. Never infer identity from a client-supplied UID, email, job ID or localStorage.
- Private responses are no-store. Never put tokens in URLs; fetch private images as blobs and revoke object URLs.
- Secrets stay in backend env, never in frontend code, `VITE_` variables or logs. Never use the Auth emulator in production. Preserve WhatsApp and Razorpay signature checks.
- Admin, staff and payment access use backend UID allowlists only.
- Public shop responses expose only published content, never contacts or originals; public caching is at most 30 seconds.

Data and repository:
- Never commit credentials, databases, uploads, generated outputs, dependencies or build artifacts. Preserve user changes and runtime data.
- Schema changes need a new numbered Supabase migration plus the equivalent SQLite initialization; keep them additive and record-preserving.

Product:
- Keep `/` as the public landing page, `/signin`, and the gated `/studio`. Keep confirmation before generation and `mock_completed` distinct from `completed`.
- No fabricated company, customer or performance claims; label AI editorial artwork.
- Do not describe the app as production-ready; launch gaps are in `CONTEXT.md` and `jewel-catalog-mvp/docs/PHASE_ONE_LAUNCH.md`.

## Current behavior (verified 11 December 2026)

- Studio: `ProductStudio.tsx` takes one product photo with multiple shot styles and submits through `POST /batches`. Uploads are JPG/PNG up to 5 MB; WebP is also accepted (photos, profile and shop pictures) but deliberately not mentioned in customer-facing text.
- Welcome credits: 2 for a verified email **or** a new WhatsApp number (once each, never both on one account), then 3 more after a completed profile and verified phone (SQL 017, extended by 019).
- Supabase migrations run 001-019; live application of 008-019 is not confirmed.

## WhatsApp image requests (built 16 December 2026, not yet checked live)

See `jewel-catalog-mvp/docs/WHATSAPP.md`. The code is in `app/whatsapp_bot.py`, `app/services/whatsapp_conversation.py`, `app/services/whatsapp_api.py` and `app/whatsapp_store.py`.
- **Accounts:** one account per phone number. The backend finds or creates the Firebase user for the sending number, so a later phone-code sign-in on the website opens the same account. Never merge accounts automatically.
- **Questions:** the chat asks the website studio's questions and builds the brief through `CatalogPreferences`. Keep the options in step with `src/StudioTiles.tsx`.
- **Credits:** one photo, one shot, one image, one credit, reserved only on Confirm, with the idempotent key `whatsapp-<request id>`. Failures refund through the wallet triggers. Try again always needs a fresh Confirm.
- **Delivery:** results go back as a full-quality PNG **document**, never a compressed image message. Deliveries are claimed on the chat row so they are not sent twice.
- **Safety:** keep the signature check, the one-time handling of each message id, and the no-logging of message text or numbers. The bot is off unless `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` are set. Supabase then requires SQL 019, with no fallback.

## Image prompt (upgraded 16 December 2026, not yet checked with real images)

See `jewel-catalog-mvp/docs/IMAGE_PROMPT.md`. The code is in `app/services/prompt_builder.py`, `recognition.py` and `image_generation.py`.
- **Photo check:** the check also returns a description of the piece (`PieceProfile`: metal, stones, finish, style, scale, pair or set, clutter to remove). It is saved in `photo_check` and passed to the brief server-side only, as `piece_profile`. Keep every field a fixed list, and keep a general fallback for older checks.
- **Brief:** the brief keeps the priority order, PRODUCT, then CUSTOMER CHOICES, then ART DIRECTION. Material lighting, cleanup, gravity and the finish standard support those sections and never override a customer's choice. No brief line may imply a shape, count, length or extra piece the reference doesn't show: no "stack", "pair" or "dangling" unless the photo check said so. Keep the word caps tested in `test_prompt_variety.py`, and preview changes for free with `scripts/preview_prompts.py`.
- **Image request:** generation sizes in `EXPORT_SIZES` stay at or above the export size, in the same ratio and in multiples of 16. `IMAGE_QUALITY` defaults to `high`. Each real image logs token counts to `jewel.image_usage`, never the prompt or seller details.

## Style, verification and commits

- TypeScript: two spaces, single quotes, no semicolons, strict checks. Python: four spaces, snake_case. Match surrounding code.
- Keep controls labeled, layouts usable on phones and animations reduced-motion safe. Preserve the luxury-studio look: ivory, olive, restrained gold, serif headings.
- Frontend changes: run `npm run build` (and `check:content` for content pages). Backend changes: run the relevant tests.
- Short descriptive commit messages; PRs list verification steps and include screenshots for UI changes.
- Keep docs accurate, separating implemented code, local verification and deployed services.
