# Ten-person Jewel Studio pilot

Run for seven days with ten invited jewellery sellers and real image generation. Measure whether sellers can create usable photos that preserve their jewellery. Each tester gets five free credits once after verifying email and phone on the same Firebase account. They can use them any day during the pilot. A successful output spends one credit. A failed output returns its reserved credit. Checkout stays disabled and Premium Catalog stays staff-only.

## Set up the pilot

1. Use a dedicated Firebase project, HTTPS Firebase Hosting, an always-on Render API, and a separate Supabase database and private bucket. Follow the database, secrets, origin, Auth, support, and deployment steps in [Phase one launch](PHASE_ONE_LAUNCH.md). Verify the applied migrations on this database. Configure a support email or WhatsApp number and enable real email and phone verification for the pilot's region.
2. Start with generation paused. Let sellers sign in and verify both contact methods. Match their verified Firebase accounts to the invitation list and set `PILOT_ALLOWED_UIDS` to their UIDs. During Day 0 use only operator test UIDs. For the participant run, replace them with participant UIDs as each invitation wave is cleared. An empty list does not restrict generation, so always pause before removing the last UID.
3. Verify the model settings and budget with up to three operator outputs. Estimate the budget using 53 outputs at the highest observed cost per output, including recognition, plus 25% for variability. Review SMS and hosting separately. Approve the spend before opening participant generation. Use a dedicated OpenAI key, backend-only secrets, spend alerts, and hard enforcement where available.
4. Apply the settings below and enable submissions only after the Day 0 checks pass. Complete a test with a simulated provider on the hosted configuration before inviting participants. Keep paid provider calls limited to the approved quality smoke checks on the real pilot backend.

| Setting | Pilot value |
| --- | --- |
| `GENERATION_MODE` | `real` |
| `GENERATION_SUBMISSIONS_ENABLED` | `0` during onboarding or incidents, `1` for approved submissions |
| `PILOT_ALLOWED_UIDS` | Nonempty and limited to the active invitation wave |
| `DAILY_USER_LIMIT` | `0` |
| `DAILY_GLOBAL_LIMIT` | `50` submitted outputs per UTC day |
| `ACTIVE_USER_LIMIT` | `1` active request per account |
| `SUBMISSION_INTERVAL_SECONDS` | `15` |
| `GENERATION_UPLOAD_CONCURRENCY` | `10` admitted generation uploads per API process |
| `JOB_EXECUTOR` | `inline` |
| `IMAGE_PROVIDER_CONCURRENCY` | `1` |
| `IMAGE_PROVIDER_INTERVAL_SECONDS` | `6` |
| `CHECKOUT_ENABLED` | `0` |
| `CATALOG_MODE` | `staff` |

## Verify before inviting

- On iPhone and Android, verify real Google sign-in, email and phone delivery, session restoration, one-time credits, upload, review, refresh, PNG download, and deletion. Use two accounts to verify that each can see only its own requests and images. Test that uninvited accounts cannot submit and ordinary participants cannot open Catalog tools.
- Check one clear standard photo, one tilted or sideways photo, and one intentionally angled shot. Check the product type, left/right details, natural drape, and visible stone placement in the result. An unclear photo should give a specific suggestion and return the reserved credit.
- With a simulated provider and isolated accounts and storage, submit one generation request from each of ten verified test accounts at the same time. Require ten `202` responses, one reservation per output, no duplicate work on retry, and a private result for each owner. Observe API responsiveness, upload latency, queue wait, worker memory, and storage errors. Keep the burst test separate from the live provider budget.
- In local development, reproduce the ten-account check from `backend/` with `uv run python -B -m unittest discover -s tests -p test_launch_policy.py -v`. This exercises HTTP admission, wallet reservations, worker completion, and owner isolation against temporary SQLite and a simulated provider. It does not measure the hosted deployment.

## Run and review

| When | What to do |
| --- | --- |
| Day 0 | Complete the deployment, budget, and verification checks. |
| Days 1–2 | Invite two jewellery sellers and observe their first sessions. Fix sign-in, generation, or download blockers before adding the next wave. |
| Days 3–6 | Invite the other eight. Ask each tester to use a photo they have permission to upload and create one product shot and one model or close-up shot. |
| Day 7 | Review the results, pause new submissions, and give testers time to download or delete their photos. |

Send the pilot URL, tasks, support contact, and retention information to each tester. Record participant codes, device, whether help was needed, time to first result, credit outcome, and whether the image preserved the piece and was usable. Ask what they would change. Keep account details, codes, and photos out of shared notes unless the tester agrees to share a photo.

Check failed jobs, credit returns, queue age, and provider spend daily. For an access incident, incorrect credit charges, or the spend stop point, set `GENERATION_SUBMISSIONS_ENABLED=0` and verify both submission routes return the paused response. Existing requests remain accessible and the queue can drain. Correct the issue and repeat the relevant checks before reopening.

Target eight of ten testers completing a download without help, 80% of reviewed results preserving key jewellery details, and 70% judged usable by the tester. Review the most common blocker before deciding whether to expand.

The [previous mock Day 0 report](PILOT_RUN_2026-11-22.md) records earlier infrastructure checks.
