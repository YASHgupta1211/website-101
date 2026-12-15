import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { createServer } from 'vite'

const outputDir = path.resolve(process.env.JEWEL_BUILD_OUTPUT_DIR || 'dist')
const server = await createServer({ mode: 'production', cacheDir: 'node_modules/.vite-prerender', server: { middlewareMode: true, hmr: false, watch: null }, appType: 'custom' })
try {
  const { guides, productVideos, contentPaths, contentPath } = await server.ssrLoadModule('/src/content/productContent.ts')
  const { contentMetadata, siteOrigin } = await server.ssrLoadModule('/src/content/contentSeo.ts')
  const { MarketingPage } = await server.ssrLoadModule('/src/MarketingPages.tsx')
  // Load React through Vite too, so the page and the renderer share one copy of React.
  const { createElement, renderToString } = await server.ssrLoadModule('/scripts/prerender-react.ts')
  const titles = new Set()
  const footerLinks = ['/explore/', '/about/', '/privacy', '/refunds']
  for (const route of contentPaths) {
    const html = await readFile(path.join(outputDir, route, 'index.html'), 'utf8')
    assert.equal((html.match(/<h1(?:\s|>)/g) || []).length, 1, route + ' needs one H1 in its HTML response')
    assert(html.includes(`data-prerendered="${route}"`), route)
    assert(!html.includes('/src/'), route + ' must not reference source files')
    for (const [, src] of html.matchAll(/<img[^>]+src="(\/assets\/[^"]+)"/g)) await readFile(path.join(outputDir, src))
    const title = html.match(/<title>(.*?)<\/title>/)?.[1]
    assert(title && !titles.has(title), 'Each content page needs a unique title')
    titles.add(title)
    assert(html.match(/<meta name="description" content="[^"]+"/))
    const footer = html.match(/<nav[^>]+aria-label="Site information"[^>]*>([\s\S]*?)<\/nav>/)?.[1]
    assert(footer, route + ' needs a site information footer')
    assert.deepEqual([...footer.matchAll(/href="([^"]+)"/g)].map(match => match[1]), footerLinks)
    assert(html.includes('aria-controls="more-navigation"'))
    const schema = JSON.parse(html.match(/id="product-content-schema" type="application\/ld\+json">([\s\S]*?)<\/script>/)[1])
    assert(schema['@graph'].some(item => item['@type'] === 'Organization'))
    if (!productVideos.length) assert(!schema['@graph'].some(item => item['@type'] === 'VideoObject'))
    assert.equal(contentPath(route.slice(0, -1)), route)
    const configured = contentMetadata(route, 'https://jewel-studio-2d0d7.web.app')
    assert.equal(configured.canonical, 'https://jewel-studio-2d0d7.web.app' + route)
    assert(configured.graph['@graph'].some(item => item['@type'] === 'BreadcrumbList'))
  }
  assert.equal(contentPath('/studio'), null)
  assert.equal(contentPath('/learn/'), null)
  assert.equal(contentPath('/learn/not-a-published-guide/'), null)
  const legacy = await readFile(path.join(outputDir, 'learn/index.html'), 'utf8')
  assert(legacy.includes('href="/explore/"') && legacy.includes('content="noindex"'))
  const about = await readFile(path.join(outputDir, 'about/index.html'), 'utf8')
  assert(!about.includes('id="videos"'))
  const explore = await readFile(path.join(outputDir, 'explore/index.html'), 'utf8')
  assert(explore.includes('id="videos"') && explore.includes('href="/learn/choose-jewellery-shot-styles/"'))
  for (const guide of guides) {
    const html = await readFile(path.join(outputDir, 'learn', guide.slug, 'index.html'), 'utf8')
    assert(html.includes('<nav class="guide-contents"'))
    assert(html.includes('<time dateTime="' + guide.published + '"') || html.includes('<time datetime="' + guide.published + '"'))
    const graph = contentMetadata('/learn/' + guide.slug + '/', 'https://jewel-studio-2d0d7.web.app').graph['@graph']
    assert(graph.some(item => item['@type'] === 'Article' && item.dateModified === (guide.updated ?? guide.published)))
    assert(graph.some(item => item['@type'] === 'BreadcrumbList' && item.itemListElement[1].name === 'Explore'))
  }
  if (process.env.VITE_SITE_URL) {
    const origin = siteOrigin(process.env.VITE_SITE_URL)
    const sitemap = await readFile(path.join(outputDir, 'sitemap.xml'), 'utf8')
    assert(sitemap.includes(`<loc>${origin}/explore/</loc>`))
    assert(!sitemap.includes(`<loc>${origin}/learn/</loc>`))
  }
  for (const value of ['http://example.com', 'https://user:password@example.com', 'https://example.com/path', 'https://example.com/?token=private']) assert.throws(() => siteOrigin(value))
  assert.equal(siteOrigin(''), '')
  // Test future video support with an in-memory fixture, never publish a fake video.
  const fixture = { slug: 'fixture', title: 'Fixture walkthrough', description: 'A test only.', youtubeId: 'abcdefghijk', thumbnailUrl: 'https://example.com/thumb.jpg', uploadDate: '2026-11-25T00:00:00Z', transcript: ['A fixture transcript.'] }
  productVideos.push(fixture)
  try {
    const html = renderToString(createElement(MarketingPage, { path: '/watch/fixture/' }))
    assert(html.includes('youtube-nocookie.com/embed/abcdefghijk'))
    assert(html.includes('A fixture transcript.'))
    assert(html.includes('href="/explore/#videos"'))
    assert(renderToString(createElement(MarketingPage, { path: '/explore/' })).includes('href="/watch/fixture/"'))
    assert(contentMetadata('/watch/fixture/').graph['@graph'].some(item => item['@type'] === 'VideoObject' && item.uploadDate === fixture.uploadDate))
  } finally { productVideos.pop() }
  console.log(`PASS ${contentPaths.length} prerendered pages, metadata, More navigation, footer links, Explore, legacy routing files and video-ready rendering.`)
} finally { await server.close() }
