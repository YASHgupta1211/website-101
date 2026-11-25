# About, articles and product videos

The public `/about/` page explains Jewel Studio's two connected workflows:
preparing jewellery images and organising them into a customer shop catalog.
It uses the existing ivory, olive and gold design and identifies the decorative
artwork separately from customer results. Preview limitations remain explicit.

`/learn/` lists three original articles:

- `/learn/prepare-jewellery-photos/`
- `/learn/from-image-to-shop-catalog/`
- `/learn/check-ai-jewellery-image-accuracy/`

Edit articles in `src/content/productContent.ts` and layouts in
`src/MarketingPages.tsx`. Keep publication dates accurate. Do not invent customer
results, team biographies, endorsements or product capabilities.

## Video section

The owner requested a prepared section without public video links. It currently
shows **Walkthroughs coming soon** and links to the written workflow. It renders
no player and publishes no VideoObject structured data.

When a real public product video is available, add an entry to `productVideos`
in `src/content/productContent.ts`. Supply its unique slug, title, description,
11-character YouTube ID, HTTPS thumbnail, actual ISO upload timestamp and a
transcript. Rebuild to create `/watch/{slug}/`, an embedded player, transcript,
metadata and VideoObject. The build rejects missing or malformed required data.
Verify the actual video permits embedding before publishing.

## Search and sharing

`npm run build` performs the normal TypeScript/Vite build and then runs
`scripts/build-content.mjs`. That script renders complete HTML for About, the
guide index and every guide/video route into `dist/`. Search engines and readers
receive article text, headings and links before JavaScript runs. React hydrates
the same components. These pages load independently of Firebase and backend APIs;
the studio and business routes retain their authentication gates.

Each content page includes a unique title and description, Open Graph/Twitter
metadata and relevant Organization, AboutPage, CollectionPage or Article schema.
Canonical URLs, absolute sharing images, breadcrumbs and `sitemap.xml` require
the actual public HTTPS origin in the frontend build environment:

```dotenv
VITE_SITE_URL=https://your-public-domain.example
```

Use the real deployed origin, without a path, query or credentials. An empty
setting deliberately omits canonical URLs and the sitemap rather than inventing
a domain. Rebuild after changing it. Generated `robots.txt` includes the sitemap
when configured and asks crawlers to skip account/tool routes. Robots directives
are not access control; backend authorization still protects private data.

Deploy the entire `dist/` directory. Existing Firebase Hosting serves the generated
directory indexes before the SPA rewrite; preserve that behavior. Vite development
uses client rendering, so use the production preview to inspect raw HTML:

```sh
npm run build
npm run check:content
npm run preview
```

After public deployment, check canonical URLs, redirects, sitemap access and
rendered pages in Search Console. Structured data does not guarantee indexing,
rich results or ranking. No hosting deployment or Search Console verification was
performed for this change.

Implementation references: Google's [JavaScript SEO guidance](https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics)
and [video structured data requirements](https://developers.google.com/search/docs/appearance/structured-data/video).

## Verification on 25 November 2026

- Production build and `npm run check:content` passed for all five generated pages.
- Checks cover unique titles, metadata, one H1, article dates/links, structured
  data, safe canonical configuration and future video rendering with an in-memory
  fixture. No fixture video is published.
- A local Edge production-preview check found About content in the HTTP response
  and with JavaScript disabled. Hydration, guide navigation/direct refresh,
  metadata and the empty video section passed without runtime/hydration errors.
- Desktop and 390-pixel phone layouts were checked, including homepage navigation
  and the signed-out studio gate. About made no Firebase/API requests.
- Screenshots were captured locally for About desktop/phone and a guide. Live
  indexing, sharing previews and real video playback remain deployment checks.

No backend, database migration or paid generation call is required for these pages.
