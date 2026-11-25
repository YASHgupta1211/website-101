# Browser, edge and origin caching

Public data uses this request path:

```text
Browser HTTP cache -> CDN/edge cache -> API -> Redis/local public cache
                                               -> main database/private object storage on a miss
```

A miss is a server-side read, not a browser redirect. Database authorization and
publication filtering remain at the origin. Private requests skip all shared
caches. Redis is optional for caching and never becomes the authoritative database.

The user explicitly permits **up to 30 seconds of stale public shop content**,
including after edits/unpublishing. Owner previews remain private and current.
No localStorage copy of identity, balances, profiles, leads or job history is added.

| Content | Browser / edge | Origin |
| --- | --- | --- |
| Published catalog JSON, explicitly public details/gold rates and published catalog images | Public, at most 30 seconds, must-revalidate, ETag/304. No stale-on-error. | Optional Redis plus bounded 30-second process cache; misses read the configured DB and private catalog objects. |
| Public GET `/plans` | 60 seconds in browser and shared caches, ETag/304. | Optional Redis and bounded 60-second local cache; misses read versioned `app/wallet.py` configuration. Plans are not database rows. |
| Shop icons | Private/no-store; publication checked on each request. | Optional Redis and five-minute render cache keyed by branding. |
| Profiles, wallet, jobs/batches, originals/results, contacts, owner preview, customer actions, manifests | Private/no-store. | No response cache. |
| Generation settings and errors | No-store. | No response cache. |
| Fingerprinted `/assets/**` | One year, public/immutable. | Firebase Hosting CDN after deployment. |
| Unhashed marketing images, general HTML and shop service worker | Store with revalidation. | Firebase Hosting after deployment. |
| About and guide/watch HTML | Browser revalidates, shared cache up to five minutes. | Prerendered HTML on Firebase Hosting after deployment. |

Public response serialization excludes owner claims, originals, leads and draft
products. Successful owner mutations invalidate origin catalog entries; a shared
Redis revision invalidates other API instances. Already cached browser/CDN copies
expire within the agreed window. Direct DB edits also become visible after expiry.
No SQL migration is needed. Cache keys separate shop, collection, product and
origin dataset. Expiry budget is reduced on origin hits rather than restarted.
Failed origin reads and oversized values are not retained; Redis failures use the
bounded local cache or main data source. After expiry, DB failures return an
uncached error instead of serving an indefinitely old catalog. Supabase failure
never switches to a local database.

The shop service worker still caches shell assets only. It does not cache catalog
API responses; the normal browser HTTP cache now handles the bounded public
responses. The customer page continues refreshing when visible and each minute;
HTTP cache hits within 30 seconds are allowed. The private `apiFetch` continues
using `no-store` and refreshed authentication tokens.

## Edge / CDN setup

`firebase.json` defines static website policies. They apply after Hosting deployment,
not to Vite development. `deploy/nginx.conf` is a local edge proxy used by the
optional [Docker queue stack](ASYNC_JOBS.md). Only GET/HEAD `/plans`,
`/suite/public/{slug}` and `/suite/public/{slug}/images/{pid}` can use its cache.
It honors origin TTLs/Vary, separates Origin/query keys, bypasses authenticated or
cookie-bearing requests, preserves origin Date for cache age, locks simultaneous
misses and revalidates ETags. Other paths pass through uncached. No stale response
fallback is enabled. `X-Cache-Status` reports MISS/HIT/REVALIDATED/BYPASS locally.

For a hosted CDN, configure this same exact allowlist, preserve query strings and
CORS Origin variations, bypass Authorization/cookies, honor Cache-Control/ETag/Age,
and disable stale-on-error and cache-everything overrides. Never cache the entire
`/suite/` tree. An API hosted directly on Render does not gain a CDN from these
headers alone: provision a CDN/proxy and set `VITE_API_URL` to that API edge origin.
No cloud CDN service was provisioned or deployed here.

## Shared Redis cache

Set backend-only `REDIS_CACHE_URL` to an optional separate Redis instance. Use an
eviction-enabled cache with a memory cap and TTLs. Never share the instance with
the non-evicting Celery broker. Keys are hashed and namespaced; cached bytes are
public only. No token, wallet, contact or owner original belongs in Redis caches.
Secrets remain runtime environment settings, not `VITE_` variables.

## Verification

Run the backend suite and frontend build:

```sh
uv run python -B -m unittest discover -s tests -v
npm run build
npm run check:content
```

Tests cover local/shared hits, expiry and remaining freshness, failed Redis reads,
malformed/oversized values, ETag/304, database fallback, publication filtering,
mutation invalidation, private headers and static Hosting rules. Real Redis/Nginx
and hosted CDN behavior still require deployment checks; local tests do not prove
that an external cache obeys TTLs. Use browser DevTools with caching enabled to
inspect actual Age/Cache-Control headers and test unpublishing past 30 seconds.

See [MDN HTTP caching](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching)
and [Cache-Control](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control).
