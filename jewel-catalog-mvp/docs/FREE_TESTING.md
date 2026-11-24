# Free phone-verification testing

Open **http://localhost:5174/business** while the demo launcher is running.

1. Choose **Continue with Google**. The local emulator popup lets you create a
   fictional Google user, such as `shop@example.invalid`; it is not a real Google
   sign-in. If a real Google page opens, close it and check that you used port 5174.
2. In My shop, use fictional phone **+16505550123** and agree to the test SMS step.
3. Click **Send code**. No SMS is sent: the six-digit code appears on the page.
4. Enter that displayed code and click **Verify phone**.
5. Save your shop details to receive **10 demo credits**. The default launcher
   uses mock images, which do not spend credits or call the image API.

The normal website at port 5173 is unchanged. Real phone ownership is not verified
by a demo code. Never use demo OTPs to admit customers to the production service.

## Start again later

From `jewel-catalog-mvp/`, run:

```powershell
npm.cmd run dev:free
```

This needs installed frontend dependencies, the backend `.venv`, Node, Python and
the official global Firebase CLI (`npm install -g firebase-tools`). Keep the
launcher running. Ctrl+C stops only its demo processes. Do not run a second copy
while these ports are in use: Auth 9099, hub 4400/4500, API 8001 and website 5174.

The launcher uses project `demo-jewel-free-test`, anonymous backend credentials,
and separate ignored SQLite/uploads/generated storage. It does not rewrite `.env`,
link billing, send SMS or use Supabase. New launches start fresh demo storage under
`backend/backups/free-test-runtime/run-*/`; older directories are retained.

## Test with real generated images

With `OPENAI_API_KEY` and the intended `IMAGE_MODEL` configured in `backend/.env`,
stop the demo launcher with Ctrl+C, then run:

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

Local integration checks confirmed: a Google-only demo owner cannot claim credits;
the emulator generates a readable OTP without SMS; linking keeps the UID; verified
shop setup grants 10 demo credits; generation stays mock/free; and the normal
frontend configuration is unaffected. Three additional auth tests check anonymous
demo credentials and reject emulation for real projects/production.
