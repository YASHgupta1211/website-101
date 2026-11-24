# Browser and server caching

Only explicitly public content is cached. No Redis or additional paid service is
required. These changes configure the application; they do not deploy it.

| Content | Browser policy | Server policy |
| --- | --- | --- |
| Public `GET /plans` | Fresh for 60 seconds; stale responses must revalidate. ETags allow an unchanged response to return 304 without a body. | Serialized JSON cached for 60 seconds, one entry, up to 64 KB. |
| Shop icons | `private, no-store` so every request checks access again. | Rendered PNGs cached for five minutes, up to 128 entries and 8 MB per process. |
| Profile, wallet, job history, originals/results, contacts, catalog APIs/images/manifests | `private, no-store`. | No response cache. |
| Generation settings and other API responses | `no-store` unless explicitly opted in. | No response cache. |
| Fingerprinted `/assets/**` JS/CSS | One year, public, immutable. | Firebase Hosting static-file delivery. |
| Unhashed `/images/**` marketing images | May be stored, but must revalidate before reuse. | Firebase Hosting static-file delivery. |
| HTML, service-worker script, other static paths | `no-cache`: revalidate before reuse. | Firebase Hosting static-file delivery. |

The static-file policies are in `firebase.json`. They apply on Firebase Hosting
after deployment, including SPA navigation paths. Vite development and preview
servers have their own header policies. The existing shop service worker still
caches shell assets only; APIs, contacts, and catalog content remain network-only.

## Correctness and privacy

`backend/app/public_cache.py` provides bounded caches with monotonic expiry,
least-recently-used eviction, and locking to avoid duplicate concurrent renders.
Oversized entries and failed renders are not stored. Each backend process owns
its cache; restarting clears it. Multiple workers do not share cache memory.

Shop publication is loaded from storage on every icon request before consulting
the render cache. The key includes shop ID, name, colour, and icon size. A branding
change selects a new render, and unpublishing blocks access immediately even if
an older render remains in server memory until expiry or eviction.

Plans are public configuration from `app/wallet.py`; changing them requires a
backend release. A browser can retain the previous response for its remaining
60-second freshness period. Wallet balances, checkout authorization, identity,
generation status, and access decisions never come from this cache. Checkout
remains disabled.

## Verification

From `jewel-catalog-mvp/backend/`:

```sh
uv run python -B -m unittest discover -s tests -v
```

The suite checks cache hits/expiry, byte/count bounds, concurrent misses, errors,
ETag matching and 304 responses, private response headers, and icon branding and
unpublishing after a cache hit. Hosting configuration is checked separately from
live delivery. After deployment, inspect response headers in browser DevTools to
verify Firebase's static-file policies; a local build does not verify deployed
headers. Use DevTools' normal cache setting when checking browser reuse.
