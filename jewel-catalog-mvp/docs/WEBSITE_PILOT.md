# Website pilot run

## Scope and working assumptions

Run a seven-day invited pilot with five participants drawn from family, friends,
and jewelers, starting after the
public website checks pass. These cohort and duration defaults can be adjusted
before invitations. Use the website, Firebase sign-in, and private Supabase
storage. Keep `GENERATION_MODE=mock`, paid image calls disabled, and SMS testing
on Firebase test numbers. This pilot measures the request workflow and usability.
A later funded phase must evaluate actual image quality and jewelry fidelity.

## Before inviting participants

- Apply SQL migrations 001, 002, and 003, verify the private bucket, and restart the
  updated backend. Confirm quotas, job claims, and deletion in the live setup.
- Deploy the frontend and backend using [the launch plan](LAUNCH_PLAN.md).
  Verify direct navigation to `/`, `/signin`, `/studio`, and `/privacy`.
- Check the deployed API URL, HTTPS origins, Firebase authorized domains,
  provider configuration, and sign-out/session restoration.
- Use two operator test accounts to verify account isolation. Foreign job IDs,
  originals, and results must return 404; unsigned private requests return 401.
- Set `PILOT_ALLOWED_UIDS` to the participating Firebase UIDs before allowing
  submissions. Participants can first sign in to establish their account UID.
- Supply an operator contact in invitations, review the privacy notice, confirm
  backup handling, and explain the preview's 30-day new-request retention.
- Verify one mock request, duplicate submission recovery, backend restart
  recovery, quota feedback, and owner-scoped deletion on the public deployment.

## Schedule

| Stage | Participants | Activity |
| --- | --- | --- |
| Day 0 | Operator and two test accounts | Complete the entry checks, record baseline behavior, and fix blocking issues |
| Days 1–2 | Two sellers | Observe one phone and one desktop session; collect feedback before expanding |
| Days 3–5 | Three additional sellers | Invite the remaining cohort if sign-in, privacy, and submission checks pass |
| Day 6 | Operator and willing testers | Retest fixes, refresh/history recovery, deletion, and clear failure messages |
| Day 7 | Operator | Review outcomes and decide whether to repeat the workflow pilot or prepare real-generation testing |

## Participant tasks

Send participants the public website address and operator contact. Explain that
this preview saves their photo and styling brief and finishes with a mock status.
Ask them to use jewelry photos they have permission to upload.

1. Sign in with Google, open the dashboard, and check/edit the account name.
2. Upload a clear JPEG, PNG, or WebP photo under 10 MB.
3. Select Female or Male and review all five guided choices. Change the model
   age, skin tone, outfit, and intended use (Product catalog, Instagram post, or WhatsApp sharing). Edit one answer from the review step.
4. Confirm once. Check that the saved request reaches `mock_completed` and the
   interface explains that an image download is unavailable in this mode.
5. Refresh and reopen the request. Confirm its original photo and saved answers.
6. Create a Product only brief. All five questions remain visible; the three
   model questions show not applicable. Review should contain presentation and
   image use, and those should be the generation preferences stored.
7. Delete a finished request and verify it disappears from account access.
8. Sign out and verify that the dashboard requires sign-in again.

Default request limits are five per account per UTC day, fifty globally per
UTC day, one active request per account, and fifteen seconds between new
requests. Schedule two submissions per participant initially. Record free-host
cold-start delays separately from time spent filling in the form.

## Record outcomes manually

Use participant codes rather than personal details in shared issue notes. Record
only the information needed to reproduce a problem; exclude tokens and customer
photos from shared logs and screenshots unless the participant agrees.

| Participant code | Device/browser | Sign-in | Five choices understood | Review/submit | Mock completion | Refresh/history | Delete | Issue reference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P01–P05 | Record during session | Pass/fail | Pass/help needed | Pass/fail | Status and observed wait | Pass/fail | Pass/fail | Short description |

Separate family/friend usability feedback from jeweler workflow feedback.
Ask which question was unclear, whether the choices matched the intended styling,
what the participant expected after confirmation, and whether they understood the
preview status. Record where operator help was needed. Analytics and feedback
collection are manual for this pilot.

## Daily operator checks and incident response

Review request failures, queue age, Supabase storage/bandwidth, and backend logs.
Check that no paid image calls were made. Reproduce failures with operator photos
and keep a short issue list with browser, steps, expected result, and actual
result. Confirm that deleted private files are cleaned while the service runs.

Stop new invitations for sign-in failures or repeated request loss. Stop
submissions immediately for cross-account access or exposed credentials; setting
`DAILY_GLOBAL_LIMIT=0` blocks new submissions after the configuration is loaded.
Fix and repeat the two-account checks before resuming. Existing cloud data and
backups should be preserved during investigation. Request quotas are separate
from a provider monetary spending limit.

## Exit criteria

- At least four of five participants complete sign-in, choices, review, and submission
  without operator assistance after onboarding.
- All submitted requests retain the correct applicable preferences and reach a
  terminal status or provide a clear recoverable error.
- No cross-account access, duplicate jobs for one request key, or paid image calls.
- Refresh/history and deletion pass for every participating account.
- Both phone and desktop sessions are reviewed, and blocking issues are retested.

Passing these criteria supports the next pilot phase. Before testing real catalog
results, approve a small image-provider budget and separately evaluate product
accuracy, visual quality, generation time, and willingness to use/pay. WhatsApp
onboarding, incoming conversations, and result delivery remain a later release.


## Execution record

See [the Day 0 report](PILOT_RUN_2026-11-22.md) for completed checks and remaining blockers. The participant testing period starts after the public entry checks pass.
