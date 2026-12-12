# Temporary public website

This runs a built website and API on this computer through a Cloudflare Quick
Tunnel. It does not deploy to Firebase Hosting or Render. The computer must stay
awake and online. The random HTTPS address changes on restart; old links and QR
codes must be replaced. Do not use this as permanent customer hosting.

## Plan and operation

1. Check real Firebase configuration, matching project IDs, Admin credentials,
   Supabase bulk columns and absence of active cloud jobs.
2. Start the official Cloudflare connector and obtain a temporary HTTPS address.
3. Add only that hostname to Firebase authorized domains, preserving existing
   entries. Build the website with real Firebase and a relative `/api` address.
4. Start the production-configured API on loopback port 8002 and the built website
   on loopback port 8787. Proxy `/api` and public manifest/image routes through
   the same HTTPS address. Neither Vite source files nor the Auth emulator are shared.
5. Verify the homepage, API health, mock-generation settings and unauthenticated
   rejection of private endpoints. Test sign-in and shop sharing from a phone.

## Start and stop

Install the official Windows x64 `cloudflared.exe` in the ignored directory
`backend/backups/temporary-share/`. From `jewel-catalog-mvp/`, run:

```powershell
backend/.venv/Scripts/python.exe scripts/temporary_share.py
```

The launcher prints the link and saves it to that directory's `address.txt`.
Logs stay there, outside source control. Press Ctrl+C to stop. Normal cleanup
removes the hostname it added; after forced termination, remove expired temporary
hostnames in Firebase Authentication → Settings → Authorized domains.

The launcher uses real Firebase identity and the configured Supabase database;
demo accounts/catalogs are separate and will not appear. It does not rewrite
`.env` or migrate cloud data. All existing ownership, consent and credit checks
remain in place. The API uses **mock generation**, with no image-provider key.
Mock requests produce no image. Existing published cloud catalog images can be
browsed. Payments remain disabled. Real phone SMS may incur provider charges.

The launcher requires Firebase configuration read/update permissions and existing
cloud migrations, including SQL 007 for bulk operations. It checks bulk columns,
not every RPC or end-to-end workflow. Real Google/phone login, uploads and PWA
installation require separate browser/device verification.

Reference: [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

## Share with live image generation

From `jewel-catalog-mvp/`, run:

```powershell
.\backend\.venv\Scripts\python.exe scripts/temporary_share.py --real-images
```

Apply the image studio and wallet migrations through 011 before starting and keep the bucket private. The launcher checks the job, entitlement, queue, and wallet schemas. It uses the configured Supabase database, real Firebase sign-in, and the server-side OpenAI key. The tunnel build is separate from the Firebase Hosting build.

Set `PILOT_ALLOWED_UIDS` to the comma-separated Firebase user UIDs approved for generation, up to ten. With an empty setting, the configured `ADMIN_UIDS` can test first. Accounts must qualify for Studio access. The pilot keeps one active request per account, a 15-second cooldown, and 50 submitted outputs per UTC day. Each new eligible account gets five welcome credits once. Image requests can incur OpenAI charges. Checkout, public catalogs, and demo sign-in stay disabled on this link.

Add `--email-only` after `--real-images` to require verified email for this pilot. Enable Google and Email link in Firebase Authentication. Either method can establish verified email, and the same UID allowlist applies to Studio and welcome credits. Apply `014_email_pilot_welcome.sql` after 011 to enable the welcome grant. Migration 014 is independent of 012 and 013. Existing balances remain usable while 014 is pending.

## Premium test subscriptions on the link

Add `--premium-test` to let real Google, email or phone accounts start a free 30-day
Premium test subscription and set up a shop on this link. No payment is taken and no
credits are granted.

```powershell
.\backend\.venv\Scripts\python.exe scripts/temporary_share.py --real-images --premium-test
```

Apply `backend/supabase/migrations/018_owner_subscriptions.sql` in the Supabase SQL
editor first; the launcher stops with a message if the table is missing. The launcher
sets `PREMIUM_SUBSCRIPTION_MODE=mock`, `PREMIUM_TEST_ON_TEMPORARY_SHARE=1` and
`CATALOG_MODE=public` for this run only. Subscriptions are stored in
`owner_subscriptions` against the signed-in Firebase account. Shops published here are
real Supabase records and stay visible on later links while their test subscription
lasts. The flag is refused on Render (`RENDER` set) and `render.yaml` keeps
subscriptions off.

## Share with demo testers

Use the following command instead of the normal real-account preview:

```powershell
backend/.venv/Scripts/python.exe scripts/temporary_share.py --demo
```

1. Share the newly printed link; previous tunnel addresses expire.
2. The tester taps **Try demo**. No account details, password or SMS are needed.
3. Upload a test photo and try the five questions and confirmation. New requests
   finish as mock requests; they do not create an AI image or spend real credits.
4. Open **Recent requests** and select **Sample image ? demo example**. Preview,
   download or **Add to my shop app**, enter a name/category and choose publication.
5. Open the profile ? **My shop**, publish the shop, save, then preview/copy its
   link or QR. Customer favourites and callbacks create local demo records only.

Each visitor has a separate shop with 10 noncash test credits. Signed sessions
last two hours, with up to 30 new sessions per API run. Demo claims work only in
this isolated API and cannot unlock normal accounts. Google/phone linking and
SMS controls are disabled. Real Firebase stores synthetic demo authentication
identities; application data/files stay in local `demo-data/`, outside Supabase.
Normal API shutdown attempts identity cleanup. Forced termination may leave
synthetic `demo-preview-` identities and expired domains requiring manual cleanup.
Use test photos only; local data is retained until deliberately removed.

Mobile checks use compact expandable navigation, stacked forms and previews,
readable controls and wrapping actions. Headless checks covered 320, 390, 768 and
1280px widths plus actual public demo sign-in at 390px; physical-device PWA
installation still needs a separate check. This preview does not enable paid
image generation or payment checkout.
