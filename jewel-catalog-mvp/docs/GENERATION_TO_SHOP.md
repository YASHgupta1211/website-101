# Generate an image, add it to a shop, preview it

1. Open **Generate image** (`/studio`), upload a photo, choose the styling and
   confirm the request. The existing generation, tracking and download flow stays
   in place. Mock mode does not create publishable images.
2. Open **My shop catalog** or **Preview my shop** at any time from the studio
   sidebar or the panel above the upload form. Both open in a new tab, keeping the
   current photo and request on the original page.
3. On a completed image or its Recent requests preview, choose **Add to my shop
   app**, set its name/category and optional price, then save a draft or published
   product. Saving an existing image updates its product rather than duplicating
   it; catalog publication uses no extra credit.
4. Choose **Preview image in my shop**. Its category opens in the customer-style
   layout and the saved product is highlighted. Drafts and unpublished shops can
   be reviewed privately before publishing.
5. **Manage catalog** links back to editing. The catalog also links to generation
   and private preview, with a preview link on each product. **Open customer shop**
   appears after both the product and shop are published. Public sharing/QR
   deployment requirements are unchanged.

## Private preview boundaries

`/business/preview` uses the authenticated business route gate, the current user's
`GET /suite/owner/catalog`, and owner-scoped product image endpoints. It does not
take a shop owner UID from the URL. Images are fetched with bearer tokens into
temporary blob URLs; tokens never appear in URLs, and blobs are revoked on
unmount. Catalog responses remain uncached. Signed-out users see sign-in, and
an account without a shop sees onboarding.

Query parameters support category selection, an individual item, collections and
highlighting the newly saved item. They select only within the current owner's
catalog. The preview labels drafts, disables customer favourites/callbacks, and
does not fetch customer records or install a public manifest/service worker.
Public `/shop/{slug}/` and its image endpoints continue rejecting unpublished
shops/products regardless of whether the owner preview was opened.

The add dialog ignores stale close events queued during development StrictMode
cleanup when the same dialog has already reopened. Intentional closing and Escape
still work; saving prevents closing through Escape until its request finishes.

## Verification

The production build and 103 isolated backend tests passed. Browser verification
uses fictional Firebase-emulator identities and synthetic completed-image
fixtures; it does not call the image provider or send real messages. Checks cover
new-tab preview preserving a selected upload, authenticated images for unpublished
shops, saving a draft from generation history, category/highlight links, phone
layout, disabled customer actions, public draft rejection and signed-out gating.
Screenshots are captured locally for the private preview. These checks do not
verify paid image generation or public deployment.
