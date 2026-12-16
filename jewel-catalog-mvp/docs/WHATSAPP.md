# WhatsApp image requests

Status (16 December 2026): built on the work computer and covered by automated tests with a
fake Meta connection. It has **not** been run against Meta, Firebase or Supabase yet. The
checks in "Testing on the personal computer" below are still to do.

## What the seller experiences

1. The seller sends any message or a jewellery photo to the business WhatsApp number.
2. **First contact:** the bot creates their account from the phone number and grants 2 welcome
   credits. It also tells them how to get 3 more on the website.
3. After the photo, the bot asks short tap-to-pick questions (lists and buttons). Sellers can also
   reply with the option number or its name.
   - **Piece:** the 9 jewellery types.
   - **Shot:** the 8 website shots, plus Surprise me.
   - **Worn shots** (Indian Bridal, Modern Wear, Close-up, Lifestyle): Female or Male, then model
     age and skin tone, each with a *You choose* option.
   - **Product shots** (Macro, Flat Lay, Shop Display): background, with *You choose*. White
     Background and Surprise me skip this question.
   - **Size:** the 5 website photo sizes.
4. A summary shows the choices and the cost (1 credit, or "Test mode: free"), with **Confirm**,
   **Change** and **Cancel** buttons.
5. **Confirm:** the bot reserves 1 credit, replies "Creating your image…", and sends the result
   when it's ready:
   - **Finished:** sent as a **full-quality PNG file** (a document, so WhatsApp does not compress
     it), with a caption and a link to `/studio/requests`.
   - **Failed:** the credit is refunded automatically, and the bot offers **Try again** and
     **New photo**. Try again shows the summary again and needs a fresh Confirm; nothing is resent
     automatically.
   - **Photo problem** (hidden, cropped and so on): the bot explains the problem and asks for a
     new photo.
   - **Test mode** (`GENERATION_MODE=mock`): the bot says no image was created and no credits
     were used.
6. Commands the seller can type at any time:
   - **new:** start over with a new photo.
   - **cancel:** stop the current request.
   - **credits:** show the balance.
   - **help:** explain how the bot works.

One request is one photo, one shot, one image and one credit.

## Accounts and credits

- **One account per phone number.** `app/whatsapp_accounts.py` finds the Firebase user with
  that number or creates one. Firebase allows a number on only one account, so signing in on the
  website with a phone code opens the same account, wallet and history.
- An email account that has already linked the same verified phone is reused.
- **Proof of the number:** WhatsApp delivers messages only from the sending number.
- **Welcome credits** (`onboarding_phones`, `catalog_reconcile_contact_credits` in SQL 019, and
  `claim_onboarding_credits` for SQLite):
  - The first 2 credits come from a new email **or** a new phone number. Each email and each
    number can give them once, and an account never gets both.
  - Completing the profile with a verified phone tops the account up to 5 in total.
  - Old 10-credit accounts are not changed.
- **Website access:** a phone sign-in whose number started on WhatsApp gets studio, wallet and
  history access. Other phone-only sign-ins keep the existing rules.
- **Not merged:** someone who signed up with an email and then uses WhatsApp from a number that
  is not on that account gets a second, separate account. The website's phone-link step
  already says "This number belongs to another account… no accounts were merged."
- **Unchanged rules:** invite lists (`PILOT_ALLOWED_UIDS`), the email-only pilot, the shared demo,
  paused submissions, cooldowns, the active-request limit and atomic credit reservations all
  apply exactly as on the website.

## How it works

| Part | File |
| --- | --- |
| Signed webhook: acknowledges at once, handles messages in the background | `app/routers/whatsapp.py` |
| Chat handling, request creation, result delivery | `app/whatsapp_bot.py` |
| Questions, answers, summary, validated brief | `app/services/whatsapp_conversation.py` |
| Meta Cloud API: send, upload and download | `app/services/whatsapp_api.py` |
| Chat state and handled message ids (SQLite and Supabase) | `app/whatsapp_store.py` |
| Supabase tables and credit function | `supabase/migrations/019_whatsapp_accounts.sql` |

- **Repeated messages:** each Meta message id is handled once (`whatsapp_messages`). Ids older
  than 7 days are pruned.
- **Confirming twice:** each confirmed request uses the key `whatsapp-<request id>`, so a
  repeated Confirm can never charge twice. Change, Try again and a new photo get new ids.
- **Photos:** photos are checked and stored like website uploads (EXIF rotation, PNG, 10 MB limit
  for WhatsApp downloads). A photo replaced before confirming is deleted unless a request uses it.
- **Delivery:**
  - Inline mode checks every 5 seconds for finished requests; Celery Beat runs
    `jewel.whatsapp_deliver` every 10 seconds.
  - Each delivery is claimed on the chat row, so two processes cannot send it twice.
  - A failed send is retried up to 5 times; after that the image stays in the website history.
  - A delivery interrupted midway is retried after 5 minutes. In rare crashes this can send the
    same result twice.
- **Concurrency:** messages from one number are handled one at a time within a process. With
  several API processes, two messages arriving at the same instant could race on the chat
  state. Credits stay safe because of the request key.

## Setup

1. **Supabase:** apply `supabase/migrations/019_whatsapp_accounts.sql` after 001–018. With the
   bot on, the API checks these tables at startup and refuses to start without them. There is
   no fallback to SQLite.
2. **Meta:** create a Meta app with WhatsApp, and note the test number's **Phone number ID** and
   an **access token**. Use a permanent system-user token outside quick tests; temporary tokens
   expire after a day.
3. **Backend `.env`** (never in frontend code or `VITE_` variables):
   ```
   WHATSAPP_ACCESS_TOKEN=...
   WHATSAPP_PHONE_NUMBER_ID=...
   WHATSAPP_APP_SECRET=...      # App settings → Basic → App secret
   WHATSAPP_VERIFY_TOKEN=...    # any long random string, also entered in Meta
   PUBLIC_WEB_ORIGIN=https://... # links in messages appear only for an HTTPS origin
   ```
   If either of the first two is set, the API refuses to start without all four.
4. **Webhook:**
   - In Meta, set the callback URL to `<public HTTPS API origin>/webhooks/whatsapp`, enter the
     verify token, and subscribe to the **messages** field.
   - For local testing, run `scripts/temporary_share.py --whatsapp`. It prints the address to
     paste, `<link>/api/webhooks/whatsapp`. The link changes on every run, so update Meta each
     time.
   - Without `--whatsapp`, the share link and `scripts/free_test.py` clear all four WhatsApp
     settings, so the bot stays off.
   - Do not combine `--whatsapp` with `--email-only`: the email-only pilot switches the bot off.
   - With `--real-images`, only accounts in the invite list can use the bot. Message the bot
     from the number already linked to your invited account, or add the new account's UID.
5. **Firebase:** the backend creates phone-number users with its Admin credentials. Phone
   sign-in on the website still needs Firebase phone authentication enabled; see the Pending
   list in `CONTEXT.md`.

Leave `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` empty to keep the bot off. Webhooks
are then still signature-checked and acknowledged, but not handled.

## Testing on the personal computer

Not done yet. Use mock generation first. Real images are billed and only the owner makes them.

1. Run `node tests/check_postgres_whatsapp.mjs` with PGlite. This checks SQL 019 on real
   PostgreSQL.
2. Apply SQL 019 to Supabase, set the `.env` values, start the share link, and verify the Meta
   webhook.
3. From a phone added as a test recipient in Meta:
   - Say hi: you should get the welcome message and 2 credits.
   - Make a product request, a worn request and a Surprise me request.
   - Try Change, cancel, new, credits, an unclear reply and an old button.
4. Check that test mode reports that no image was created. Then, deliberately, make one real
   image and confirm that a PNG file arrives at full size.
5. Check failure and refund (for example a photo-problem result), Try again, and the
   no-credits message.
6. Sign in on the website with the same number. Check that the same history and wallet appear,
   and that completing the profile adds 3 credits.
7. Check that a second Firebase account cannot claim the same number's credits.

## Limits and follow-ups

- **Replies outside 24 hours:** free-form replies are allowed for 24 hours after the seller's
  last message. Results normally arrive within minutes. A result delayed beyond 24 hours would
  need an approved message template, which is not built.
- **Abandoned photos:** a photo sent but never confirmed stays stored until the seller sends
  another photo or types new or cancel.
- **Language:** replies are in English only.
- **Production:** going live needs a verified Meta business, a production phone number and a
  display-name review.
