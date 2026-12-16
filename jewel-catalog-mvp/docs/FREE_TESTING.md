# Free Image Studio testing

Open **http://localhost:5174/** and choose **Try Image Studio**.

The launcher signs you in automatically as the fictional local account
`dev-owner@example.invalid` (verified email and phone), so the sign-in screen is
skipped. Its jobs stay with it across restarts of the same runtime. **Sign out**
stays signed out in that browser tab. Start with `-- --sign-in` to test the
sign-in screen (the steps below). This works only in a development build against
the `demo-jewel-free-test` emulator. Production builds strip the code, and the
real-Firebase share link never signs anyone in automatically.

To test sign-in by hand:

1. Use fictional phone **+16505550123**. Choose **Send verification code**.
   The emulator displays a new six-digit code on the page without sending SMS.
2. Enter that code. On the Studio verification screen, use the prefilled
   fictional email or enter another one, then click **Verify email**.
3. Claim the welcome credits in Studio or Wallet. Submit a photo and confirm the
   styling choices. The request finishes as a mock preview without making an image
   or spending a credit.

You can also sign in by test email link first, then link the fictional phone.
The homepage leads with Image Studio. The Plans section and Premium Catalog
navigation let you explore the separate catalog subscription and private setup.
After creating a private test shop, its catalog offers a labelled sample image
so you can try adding a product in mock mode.

The normal website at port 5173 is unchanged. Real phone ownership is not verified
by a demo code. Never use demo OTPs to admit customers to the production service.

## Start again later

From `jewel-catalog-mvp/`, run:

```powershell
npm.cmd run dev:free
```

For a mock-only walkthrough as an anonymous guest, run
`npm.cmd run dev:free -- --guest`. To see the sign-in screen instead of the
automatic local sign-in, run `npm.cmd run dev:free -- --sign-in`.

This needs installed frontend dependencies, the backend `.venv`, Node, Python and
the official global Firebase CLI (`npm install -g firebase-tools`). Keep the
launcher running. Ctrl+C stops only its demo processes. Do not run a second copy
while these ports are in use: Auth 9099, hub 4400/4500, API 8001 and website 5174.

The launcher uses project `demo-jewel-free-test`, anonymous backend credentials,
and separate ignored SQLite/uploads/generated storage. It does not rewrite `.env`,
link billing, send SMS or use Supabase. New launches start fresh demo storage under
`backend/backups/free-test-runtime/run-*/`; older directories are retained.

## Test with real generated images

With `OPENAI_API_KEY` and the intended `IMAGE_MODEL` configured in `backend/.env`
(and optionally `IMAGE_QUALITY`, default `high`), stop the demo launcher with Ctrl+C,
then run:

```powershell
npm.cmd run dev:test-images
```

Phone codes remain free/local, but **image API calls are billed**. Each successful
image uses one demo credit; failed requests refund their reserved credit. Only the
backend receives the image API key. The banner identifies live versus mock images.
This remains a local test website, separate from production users and Supabase.

After generation, choose **Add to my shop app**, enter a product name and category
(choose an existing category or type a new one), then save. Price is optional.
Publishing the product uses no additional credit. Publish the shop in **My shop**
to make its products visible, then use **Open my shop app** to view that category.

To preserve the same demo account and shop between runs, use the runtime path
printed by the launcher. It exports demo identities on normal shutdown:

```powershell
npm.cmd run dev:test-images -- --resume "C:\path\to\backend\backups\free-test-runtime\run-..."
```

The resume path must be an existing directory inside this repository's demo
runtime folder. An abrupt process termination can lose identities created since
the last export; shop data and image files are retained locally.

The free-test banner and in-page code are development-only and require a demo
Firebase project. Real-project emulation and production emulator settings fail
closed. Production phone verification still requires actual provider setup.

## Verified

Local auth tests check anonymous demo credentials and reject emulation for real
projects and production. The Image Studio API requires both verified contacts
for a new welcome claim and uses mock generation by default.
