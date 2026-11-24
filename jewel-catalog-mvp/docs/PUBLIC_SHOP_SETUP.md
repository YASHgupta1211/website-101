# Put shop links and QR codes online

`localhost` and `127.0.0.1` mean the device opening the link. A QR code containing
either address cannot reach this computer from a customer's phone. A shop PWA
also needs a reachable HTTPS website and API. Sharing a QR does not install an app:
customers open the shop, then choose **Add shop app** or **Add to Home Screen**.

## Deploy the API first

1. Ensure the reviewed application changes are pushed to the intended GitHub
   repository. Never include `.env`, Admin JSON, databases or customer images.
2. In [Render](https://dashboard.render.com/), connect that repository and create
   a Blueprint using the prepared root `render.yaml` (Docker web service).
3. Set its prompted Firebase/Supabase configuration. Upload the Firebase Admin
   JSON as the secret file `firebase-admin.json`, used at
   `/etc/secrets/firebase-admin.json`. Never use the demo Auth emulator publicly.
4. After deployment, record the actual HTTPS API URL and verify `/health`.

Use these production settings, replacing the example API URL:

```dotenv
APP_ENV=production
DATA_BACKEND=supabase
FIREBASE_PROJECT_ID=jewel-studio-2d0d7
PUBLIC_WEB_ORIGIN=https://jewel-studio-2d0d7.web.app
PUBLIC_API_ORIGIN=https://YOUR-SERVICE.onrender.com
ALLOWED_ORIGINS=https://jewel-studio-2d0d7.web.app,https://jewel-studio-2d0d7.firebaseapp.com
```

The Blueprint defaults to mock generation. To deliberately enable billed images
on this public backend, configure its `OPENAI_API_KEY` and intended `IMAGE_MODEL`
as private environment settings, then set `GENERATION_MODE=real`. Supabase SQL
001–005 must be applied. Remove emulator settings; retain the intended pilot UID
allowlist. Image calls and real SMS have separate billing from website hosting.

## Deploy the website

The intended Firebase address above is not live until deployment succeeds.
From `jewel-catalog-mvp/`, sign in to the Firebase CLI, set the actual API URL for
the build, and deploy:

```powershell
firebase.cmd login --reauth
$env:VITE_API_URL = 'https://YOUR-SERVICE.onrender.com'
npm.cmd run build
firebase.cmd deploy --only hosting --project jewel-studio-2d0d7
```

Keep the real Firebase web configuration; omit `VITE_FIREBASE_AUTH_EMULATOR_URL`.
Authorize the deployed hostname in Firebase Authentication. The existing
`firebase.json` supplies SPA rewrites and the shop service-worker headers.

## Verify sharing on a phone

1. Open the HTTPS website using mobile data, with Wi-Fi off.
2. Sign in through the real providers, publish the shop and at least one product.
   The separate local demo account, shop and photos are not automatically migrated.
3. In **My shop**, choose **Check sharing again**, then copy the public link or
   download a new QR. Old localhost QR images remain invalid and must be replaced.
4. Scan it on another phone. Check the category, photos and optional prices.
5. Choose **Add shop app**. On iPhone, use Safari → Share → Add to Home Screen;
   on Android, use the supported browser's install/home-screen action.

Copy-link and customer QR actions stay disabled for computer-only/insecure
addresses, demo Auth, and unpublished shops/collections. Both actions use the same
backend-configured website address. These checks validate configuration; they do
not prove DNS reachability or replace the real-phone test.

Official references: [Firebase Hosting](https://firebase.google.com/docs/hosting/quickstart),
[Render FastAPI deployment](https://render.com/docs/deploy-fastapi),
[PWA installation](https://web.dev/learn/pwa/installation).
