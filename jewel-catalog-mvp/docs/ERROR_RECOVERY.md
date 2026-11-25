# Global exception recovery

Unexpected frontend failures redirect to `/error`, a standalone recovery page
that loads without Firebase, account state, API requests or the normal site
header. It offers **Try again** and **Return home**. A customer browsing a shop
gets **Return to the shop** instead. The previous page's allowlisted pathname is
stored in session storage; queries, tokens, error messages and stack traces are
never copied to the recovery URL or displayed.

`GlobalErrorBoundary` wraps the authentication provider and the application.
`main.tsx` imports those modules asynchronously so bootstrap failures also have
a recovery route. Global listeners cover uncaught event errors, unhandled promise
rejections and Vite preload failures. The `/error` route does not automatically
redirect again. Browser storage is optional, and external/unknown retry paths
fall back to Home. Retry performs a fresh navigation rather than replaying a
failed upload, purchase, catalog change or generation request.

## Recoverable failures stay local

Existing handled API/network, validation and sign-in errors keep their retry or
sign-in controls. They do not trigger global navigation or automatic sign-out.
Intentional `AbortError` cancellation is ignored. A broken individual image does
not redirect the whole application. Studio recovery reminds users to check Recent
requests before starting another generation because the backend may still be
processing the previous request. Unsaved form changes may need to be re-entered
after a fatal redirect; account identity and owner-scoped backend data are not
altered by visiting the recovery page.

## Backend failures

The HTTP middleware returns a generic JSON 500 for an unexpected exception raised
before the response starts. Its `error_reference` is logged with the exception
class, without the raw exception message, credentials or customer payload. Error
responses use `private, no-store`, and allowed frontend origins retain CORS
access. Existing HTTP/auth/validation errors keep their status codes and existing
service-specific handlers remain in use. API requests are never redirected to an
HTML page. Worker failures still use the job's `failed` state.

This is application-level recovery. A stopped server or a failure to download the
initial browser entry script cannot be repaired by a handler that has not loaded.
Streaming failures after headers start cannot be replaced with a new JSON response.

## Verification

The isolated backend suite has 110 tests, including generic-error privacy,
reference uniqueness, no-store headers, allowed/foreign CORS origins and preserved
HTTP status codes. The frontend production build and browser checks cover React
rendering failures, uncaught event errors, unhandled async failures, failed app
bootstrap, recovery navigation, cancelled requests, handled API outages, shop
return links, storage restrictions and redirect-loop prevention. No paid provider
calls or real messages are required.
