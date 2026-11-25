import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { createElement } from 'react'
import { renderToString } from 'react-dom/server'
import { createServer } from 'vite'

const server = await createServer({ mode: 'production', server: { middlewareMode: true, hmr: false, watch: null }, appType: 'custom' })
try {
  const { guides, productVideos, contentPaths, contentPath } = await server.ssrLoadModule('/src/content/productContent.ts')
  const { contentMetadata, siteOrigin } = await server.ssrLoadModule('/src/content/contentSeo.ts')
  const { MarketingPage } = await server.ssrLoadModule('/src/MarketingPages.tsx')
  const titles = new Set()
  for (const route of contentPaths) {
    const html = await readFile(path.join('dist', route, 'index.html'), 'utf8')
    assert.equal((html.match(/<h1(?:\s|>)/g) || []).length, 1, route + ' needs one H1 in its HTML response')
    assert(html.includes(`data-prerendered="${route}"`), route)
    const title = html.match(/<title>(.*?)<\/title>/)?.[1]
    assert(title && !titles.has(title), 'Each content page needs a unique title')
    titles.add(title)
    assert(html.match(/<meta name="description" content="[^"]+"/))
    const schema = JSON.parse(html.match(/id="product-content-schema" type="application\/ld\+json">([\s\S]*?)<\/script>/)[1])
    assert(schema['@graph'].some(item => item['@type'] === 'Organization'))
    if (!productVideos.length) assert(!schema['@graph'].some(item => item['@type'] === 'VideoObject'))
    assert.equal(contentPath(route.slice(0, -1)), route)
    const configured = contentMetadata(route, 'https://jewel-studio-2d0d7.web.app')
    assert.equal(configured.canonical, 'https://jewel-studio-2d0d7.web.app' + route)
    assert(configured.graph['@graph'].some(item => item['@type'] === 'BreadcrumbList'))
  }
  assert.equal(contentPath('/studio'), null)
  assert.equal(contentPath('/learn/not-a-published-guide/'), null)
  for (const guide of guides) {
    const html = await readFile(path.join('dist/learn', guide.slug, 'index.html'), 'utf8')
    assert(html.includes('<nav class="guide-contents"'))
    assert(html.includes('<time dateTime="' + guide.published + '"') || html.includes('<time datetime="' + guide.published + '"'))
    assert(contentMetadata('/learn/' + guide.slug + '/').graph['@graph'].some(item => item['@type'] === 'Article'))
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
    assert(contentMetadata('/watch/fixture/').graph['@graph'].some(item => item['@type'] === 'VideoObject' && item.uploadDate === fixture.uploadDate))
  } finally { productVideos.pop() }
  console.log(`PASS ${contentPaths.length} prerendered pages, unique metadata, headings, structured data, safe canonicals, guide links/dates and video-ready rendering.`)
} finally { await server.close() }
