# Next steps on the personal computer

Written on 16 December 2026, from the work computer. Two pieces of work are built and pass their
automated tests but have not been tried for real:

- **Part A: WhatsApp image requests** (steps 1–9). The bot has never talked to the real Meta,
  Firebase or Supabase services.
- **Part B: the image prompt upgrade** (steps B1–B6). No real image has been made with the new
  prompt, the larger sizes or the quality setting.

Step 1 is shared, so do it first. Then do Part A and Part B in either order.

**Easiest way:** open Claude Code in this project and say *"Follow PERSONAL_COMPUTER_STEPS.md"*.
Claude will run the commands and walk you through the parts only you can do (Meta, Supabase,
your phone, judging images).

Background: [jewel-catalog-mvp/docs/WHATSAPP.md](jewel-catalog-mvp/docs/WHATSAPP.md) and
[jewel-catalog-mvp/docs/IMAGE_PROMPT.md](jewel-catalog-mvp/docs/IMAGE_PROMPT.md). Status: the
"Handoff" sections in [CONTEXT.md](CONTEXT.md).

---

# Part A: WhatsApp image requests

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

**Expected:** `Ran 260 tests … OK`. The `test_launch_policy` upload-timing test can time out when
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

---

# Part B: the image prompt upgrade

What changed:
- **Photo check:** it now also describes the piece (metal, stones, finish, style, size, pair or set,
  and clutter to remove).
- **Prompt:** it uses that description to light each material correctly, clean up the photo, keep
  the true size, follow gravity, keep the whole piece sharp and avoid common AI mistakes.
- **Image size:** images are generated a little larger and only ever shrunk.
- **New settings:** `IMAGE_QUALITY` chooses the quality, and every real image logs its token count.

Details: [jewel-catalog-mvp/docs/IMAGE_PROMPT.md](jewel-catalog-mvp/docs/IMAGE_PROMPT.md).

## B1. Read the new prompts (free, 5 minutes)

From `jewel-catalog-mvp/`:

```powershell
backend/.venv/Scripts/python.exe scripts/preview_prompts.py
```

**Expected:** five prompts (temple necklace, diamond ring, pearl earrings, polki set, oxidised
payal), each 380–620 words. Read one or two. If any wording looks wrong for your customers, note
it for Claude.

## B2. Get some test photos ready (you)

Pick **5 real product photos** of different kinds: one gold piece, one diamond or CZ piece, one
pearl piece, one polki or kundan piece, and one oxidised silver piece. Ordinary phone photos are
fine. One with a price tag or a hand in it is a useful test.

## B3. Make real images at the default quality (billed, about $1 / ₹90)

1. In `jewel-catalog-mvp/backend/.env`, add `IMAGE_QUALITY=high`, or leave it out, since high is
   the default.
2. From `jewel-catalog-mvp/`, start the local site with real images:

   ```powershell
   backend/.venv/Scripts/python.exe scripts/free_test.py --real-images
   ```

3. For each photo, make **3 looks**: White Background, Studio, and one worn style (Modern Wear or
   Indian Bridal). Use the Catalogue size. That is 15 images, about $0.065 each.

Check each image:
- [ ] The piece is identical to the photo: same stones, count, motifs and shape.
- [ ] The metal colour is true: gold not brassy or orange, silver not blue.
- [ ] Polki and kundan look flat and glassy, not sparkly like diamonds. Pearls have a soft glow.
- [ ] Oxidised silver keeps its dark recesses and is not polished bright.
- [ ] Price tags, hands, boxes and threads from the photo are gone.
- [ ] Small pieces stay small on the model and are not enlarged.
- [ ] Chains, earrings and payals hang naturally, and the ring sits at the base of the finger.
- [ ] Nothing is added on the model: a single kada stays single, studs stay studs, a long
      necklace keeps its length, and a necklace photographed with its earrings is worn alone.
- [ ] For a ring photographed on a hand: the model's hand is still there in worn shots, with the
      ring on it.
- [ ] The whole piece is sharp. There is no plastic or CGI look, and no extra jewellery.

## B4. Check what the images actually cost (free, 5 minutes)

The newest run folder is in `jewel-catalog-mvp/backend/backups/free-test-runtime/`. Open its
`backend.log` and find the lines with `jewel.image_usage`. Each one looks like:

```
jewel.image_usage job=… model=gpt-image-2.5-sunburst quality=high size=1152x1536 input_text=… input_image=… output=… total=… estimated_usd=0.0650
```

**Expected for Catalogue at high:** about 1,600 `output` tokens and about $0.065. Give Claude a
few of these lines; they hold no private data.

To see what the photo check said about each piece, run this from `jewel-catalog-mvp/`:

```powershell
$run = Get-ChildItem backend/backups/free-test-runtime -Directory | Sort-Object LastWriteTime | Select-Object -Last 1
backend/.venv/Scripts/python.exe -c "import sqlite3,sys; [print(r[0]) for r in sqlite3.connect(sys.argv[1]).execute('select photo_check from jobs where photo_check is not null order by rowid desc limit 5')]" (Join-Path $run.FullName 'jobs.db')
```

**Expected:** each line has `"decision": "clear"` and a `"profile"` with `metal`, `stones` and so
on. Check that the metal and stones match your pieces. If they are often wrong, tell Claude;
`VISION_MODEL` can be changed to a stronger model.

## B5. Compare higher quality and the newer model (billed, you decide how many)

Repeat **2 or 3 of the same looks** from B3 after each of these changes. Stop the script with
Ctrl+C and start it again after editing `.env`:

1. `IMAGE_QUALITY=xhigh`: about $0.10 per Catalogue image.
2. `IMAGE_QUALITY=max`: about $0.21 per Catalogue image.
3. `IMAGE_QUALITY=high` with `IMAGE_MODEL=gpt-image-2.6-sunburst`: OpenAI's newer model. Its
   price is unknown. The log shows its tokens but no dollar estimate, because only 2.5 prices are
   known.

Compare the detail: prongs, chain links, stone edges, skin. Also compare the cost in the log
lines. Then choose the quality and model to keep, and leave those values in `.env`.

## B6. Tell Claude what happened

Report:
- which quality and model you chose;
- any image that broke a B3 check, with the look and what went wrong;
- a few `jewel.image_usage` lines.

**If something goes wrong:**
- **Every real image fails right away:** the larger sizes are new and OpenAI's size rules for
  this model aren't fully documented. Check `backend.log` for an error about `size`. The credit is
  refunded automatically. Give Claude the error line.
- **The site won't start and mentions `IMAGE_QUALITY`:** the value isn't one of low, medium,
  high, xhigh, max or auto.
- **A timeout at xhigh or max:** these can take several minutes. The app waits up to 4 minutes
  for xhigh and 5 for max. Tell Claude if they still time out.
