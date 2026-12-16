# Next steps on the personal computer: WhatsApp image requests

Written on 16 December 2026, from the work computer. The WhatsApp bot is built and passes its
automated tests, but it has never talked to the real Meta, Firebase or Supabase services.
These steps do that. Work through them in order.

**Easiest way:** open Claude Code in this project and say *"Follow PERSONAL_COMPUTER_STEPS.md"*.
Claude will run the commands and walk you through the parts only you can do (Meta, Supabase,
your phone).

Background: [jewel-catalog-mvp/docs/WHATSAPP.md](jewel-catalog-mvp/docs/WHATSAPP.md). Status:
"Handoff: WhatsApp image requests" in [CONTEXT.md](CONTEXT.md).

---

## 1. Get the latest code (about 5 minutes)

In PowerShell, from the project folder:

```powershell
git pull
cd jewel-catalog-mvp
npm.cmd ci
cd backend
uv sync
uv run python -B -m unittest discover -s tests
```

**Expected:** `Ran 247 tests … OK`. The `test_launch_policy` upload-timing test can time out when
the computer is busy; run it again if that is the only failure.

## 2. Check the new database migration offline (free, about 2 minutes)

From the repository root:

```powershell
$qa = Join-Path $env:TEMP 'jewel-whatsapp-postgres'
npm.cmd install --prefix $qa --no-save --package-lock=false --ignore-scripts @electric-sql/pglite
node jewel-catalog-mvp/backend/tests/check_postgres_whatsapp.mjs (Join-Path $qa 'node_modules/@electric-sql/pglite/dist/index.js')
```

**Expected:** a line starting `PASS PostgreSQL WhatsApp accounts`. If it fails, stop here and give
Claude the error.

## 3. Apply migration 019 to Supabase (you, about 2 minutes)

1. Open your Supabase project, then **SQL Editor** → **New query**.
2. Check whether migrations **012–017** are applied; the old Pending list asks you to confirm
   this. If you're unsure, ask Claude to check the tables first.
3. Paste the whole of `jewel-catalog-mvp/backend/supabase/migrations/019_whatsapp_accounts.sql`
   and click **Run**.

**Expected:** "Success. No rows returned". The migration only adds tables and functions; it
changes no existing data.

## 4. Set up WhatsApp in Meta (you, about 15 minutes, free)

Meta's screens change often, so the names below may differ slightly.

1. Go to <https://developers.facebook.com> → **My Apps** → **Create app**. Choose a business
   type, and add the **WhatsApp** product.
2. Open **WhatsApp → API Setup**. Meta gives you a free **test phone number**. Copy:
   - **Phone number ID**: a long number. This is *not* the phone number itself.
   - **Temporary access token**: it expires after 24 hours. For longer testing, create a
     permanent token: Business settings → System users → Generate token, with the
     `whatsapp_business_messaging` and `whatsapp_business_management` permissions.
3. In the same screen's **To** field, add **your own mobile number** as a test recipient and
   confirm it with the code Meta sends. The test number can only message up to 5 such numbers.
4. Go to **App settings → Basic** and copy the **App secret**.
5. Make up a long random **verify token**, for example by running
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

## 5. Add the settings to `jewel-catalog-mvp/backend/.env` (you)

Never put these in the frontend `.env` or share them.

```
WHATSAPP_ACCESS_TOKEN=<token from step 4.2>
WHATSAPP_PHONE_NUMBER_ID=<Phone number ID from step 4.2>
WHATSAPP_APP_SECRET=<App secret from step 4.4>
WHATSAPP_VERIFY_TOKEN=<your random string from step 4.5>
```

Local testing with `npm run dev:free` keeps working; it switches the bot off.

## 6. Start a public link with the bot on (free with mock images)

From `jewel-catalog-mvp/`:

```powershell
backend/.venv/Scripts/python.exe scripts/temporary_share.py --whatsapp
```

**Expected:** it prints `PUBLIC WEBSITE: https://….trycloudflare.com` and
`WHATSAPP WEBHOOK (paste into Meta…): https://…/api/webhooks/whatsapp`.

- If it says *Apply 019…*, step 3 isn't done.
- If it says *Set WHATSAPP_…*, a value is missing from step 5.
- Do **not** add `--email-only`: that mode switches the bot off.

Then in Meta, go to **WhatsApp → Configuration → Webhook → Edit**:
1. **Callback URL:** the printed WHATSAPP WEBHOOK address.
2. **Verify token:** the value from step 4.5.
3. Click **Verify and save**.
4. Under **Webhook fields**, **subscribe to `messages`**.

The link changes every time you restart the script, so repeat these four steps after each
restart.

## 7. Test with mock images (free, about 15 minutes)

Message the Meta **test number** from your phone and tick each check:

- [ ] Say **hi**. You get a welcome message, and the wallet on the website shows 2 credits for a
      new account. If your number is already on your website account, you get no extra credits,
      which is correct.
- [ ] Send a jewellery photo, then pick Ring → Shop Display → background *You choose* →
      Catalogue. A summary arrives with Confirm, Change and Cancel buttons and says "Test mode".
- [ ] Tap **Confirm**. You get "Creating your image…", then within about 10 seconds "test mode,
      no image was created".
- [ ] Try a **worn shot** (for example Modern Wear): it asks Female or Male, age and skin tone.
- [ ] Try **Surprise me**: it asks only the size.
- [ ] Reply with a number such as **2**, an option name, and a word like **banana**. Banana
      should make it ask the same question again.
- [ ] Type **change**, **cancel**, **new** and **credits**; each should behave as named.
- [ ] Sign in on the **website** (the PUBLIC WEBSITE link) with the **same phone number**. The
      same account opens, and the WhatsApp requests appear in Recent creations.
- [ ] Complete your profile on the website: name, city and role. You get **3 more credits**, 5 in
      total for a new account.

## 8. One real image (billed: you decide when)

Stop the script with Ctrl+C, then start it with real images:

```powershell
backend/.venv/Scripts/python.exe scripts/temporary_share.py --whatsapp --real-images
```

- Only invited accounts can use the bot in this mode. Use the number already linked to your
  invited account, or add the new account's UID to `PILOT_ALLOWED_UIDS`. The UID is in the
  Firebase console → Authentication.
- Update the Meta callback URL (step 6), make **one** request and confirm it.

Check:
- [ ] The summary says "This uses 1 credit".
- [ ] The result arrives as a **file** (PNG), not a compressed photo.
- [ ] Opening the file shows the full resolution.
- [ ] Your balance went down by exactly 1.

## 9. Tell Claude what happened

Report what passed and what failed, with the exact message or error text. Claude will then fix
anything that's wrong, and update `CONTEXT.md`, `docs/WHATSAPP.md` and this file. Once
everything passes, this file can be deleted.

**If something goes wrong:**
- **The bot doesn't reply at all:**
  1. Check that the script is still running.
  2. Check that the callback URL matches the current link.
  3. Check that `messages` is subscribed in Meta.
  4. Check that your phone is in the test-recipient list.
- **"This number cannot use Jewel Studio right now":** the Firebase account for that number is
  disabled.
- **"temporarily unavailable"** or **"Sorry, something went wrong on our side":** look at
  `jewel-catalog-mvp/backend/backups/temporary-share/api.log`. It shows only error names, never
  messages or numbers. Give Claude the lines that mention WhatsApp.
- **"not available on WhatsApp yet":** the link was started with `--email-only` or `--demo`.
- **`WhatsAppError` in `api.log`:** most often the temporary token has expired (24 hours), or the
  Phone number ID is wrong. Make a new token, or use a permanent one.
