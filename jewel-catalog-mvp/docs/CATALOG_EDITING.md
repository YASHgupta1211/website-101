# Catalog editing

Open **My shop catalog** (`/business/catalog`) from Generate image or your profile.
The board appears above the product form. **Drag & drop catalog** in Generate
image links directly to `/business/catalog#catalog-board` and scrolls there after
loading, including on phone screens. Choosing an image then scrolls to its form.

- Drag a card from **Finished images ready to add** into the add area. Or choose
  **Add to catalog** on that card. This fills the product form; it does not publish
  automatically. Choose a name/category and optional price, then save. New picks
  start as drafts. Only account-owned completed generations can be added.
- Drag a product onto another product to change its position. **Move earlier**
  and **Move later** provide the same operation on a phone or keyboard. Order
  saves automatically and survives refresh. Save failures roll back the display
  and offer Reload; stale/incomplete order requests are rejected.
- Choose **Remove**, then **Confirm removal**, to hide a product from the catalog,
  collections and new public image access. **Keep image** cancels. The generated
  image, catalog asset and credit ledger are retained. If its completed generation
  is still available, it can be added again with the same product ID.
- **Preview in my shop** keeps the existing private preview workflow. Public
  pages show only published products in a published shop. Explicit collection
  product order is independent from the overall shop order.

The finished-image tray loads at most 12 available images initially; **Show more**
loads another batch. Images use authenticated blob fetches and revoke URLs when
unmounted. Raw file/link drops are not accepted into the catalog; use Generate
image to create a finished result first. There are no extra image-provider calls
or credit charges for adding, ordering or removing catalog entries.

## Persistence

Owner-scoped PUT `/suite/owner/catalog/order` accepts the complete, unique list of
active product IDs. The backend checks its shop ownership and rejects missing or
foreign products. New products append after the saved order. Layout is a private
record in the existing collections storage, with `kind=catalog_layout` and
`published=false`. It is excluded from all user-facing collection lists. Keeping
it separate avoids overwriting shop details or daily rates during reordering.
SQLite and Supabase use the same existing JSON storage; no SQL migration is needed.

DELETE `/suite/owner/products/{id}` is idempotent and marks the owned entry removed
and unpublished. Owner catalog responses omit removed products and strip their
IDs from visible collections. Customer metadata/images immediately enforce the
new state on the next request. Previously downloaded files cannot be recalled.
Catalogue assets and historical customer/credit records are retained; this action
is not account/data erasure. Existing generation deletion and retention behavior
is unchanged.

## Verification

All 107 backend tests passed, including persisted order, collection order remaining
independent, stale/duplicate/foreign ID rejection, removal and re-adding, preserved
generation/credits, and simulated Supabase failure behavior. The production build
passed. Browser checks used a fictional demo shop and synthetic completed-image
fixtures, without paid generation or real messages. Native desktop drag gestures
verified product reordering and finished-image selection. Refresh and anonymous
catalog checks confirmed the same saved order. A simulated save failure rolled
back the order. Cancel/confirm removal, private result access, unchanged credits,
phone-width layout and actual Enter-key reordering also passed. Local screenshots
were captured. Touchscreen dragging itself is not verified; the move/add buttons
provide the phone interaction.

## Generated images only

Catalog entries must reference an owned, completed Jewel Studio generation.
Direct file uploads, outside image URLs and client-supplied storage paths/assets
are not accepted. Product create/edit endpoints accept JSON metadata only;
multipart uploads receive a clear HTTP 415 response. Adding a completed image
to the catalog uses no extra credit. Public sharing requires active
[Premium Catalog access](PREMIUM_CATALOG.md).

Verified on 1 December 2026: all 23 business-suite tests and the frontend build
passed, including rejection of external URLs, forged storage fields and direct
multipart uploads with no balance or catalog changes. UI screenshots were not
recaptured; browser automation remains unavailable in this session.
