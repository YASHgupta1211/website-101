import { mkdir, readdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { createServer, loadEnv } from 'vite'

const root = process.cwd()
const outputDir = path.resolve(root, process.env.JEWEL_BUILD_OUTPUT_DIR || 'dist')
const env = { ...loadEnv('production', root, 'VITE_'), ...process.env }
// Keep this server's dependency cache apart from a running dev server's.
const server = await createServer({ mode: 'production', cacheDir: 'node_modules/.vite-prerender', server: { middlewareMode: true, hmr: false, watch: null }, appType: 'custom' })
// Server rendering sees source image paths (/src/assets/...). Point them at the hashed build files.
const builtAssets = await readdir(path.join(outputDir, 'assets')).catch(() => [])
function builtAssetUrl(sourcePath) {
  const { name, ext } = path.posix.parse(sourcePath)
  const matches = builtAssets.filter(file => file.startsWith(name + '-') && file.endsWith(ext) && /^[A-Za-z0-9_-]{8}$/.test(file.slice(name.length + 1, -ext.length)))
  if (matches.length !== 1) throw new Error(`Prerender could not find one built file for ${sourcePath} (found ${matches.length}).`)
  return '/assets/' + matches[0]
}
const withBuiltAssets = html => {
  const result = html.replace(/\/src\/assets\/[A-Za-z0-9_./-]+?\.(?:webp|png|jpe?g|svg|gif|avif)/g, builtAssetUrl)
  if (result.includes('/src/')) throw new Error('Prerendered HTML still contains a /src/ path.')
  return result
}
const escape = value => String(value).replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]))
try {
  const { contentPaths, productVideos } = await server.ssrLoadModule('/src/content/productContent.ts')
  const { contentMetadata, siteOrigin } = await server.ssrLoadModule('/src/content/contentSeo.ts')
  const { MarketingPage } = await server.ssrLoadModule('/src/MarketingPages.tsx')
  // Load React through Vite too, so the page and the renderer share one copy of React.
  const { createElement, renderToString } = await server.ssrLoadModule('/scripts/prerender-react.ts')
  const origin = siteOrigin(env.VITE_SITE_URL || '')
  for (const video of productVideos) {
    const thumbnail = new URL(video.thumbnailUrl)
    if (!/^[a-z0-9-]+$/.test(video.slug) || !/^[A-Za-z0-9_-]{11}$/.test(video.youtubeId) || !video.title || !video.description || thumbnail.protocol !== 'https:' || !/^\d{4}-\d{2}-\d{2}T/.test(video.uploadDate) || Number.isNaN(Date.parse(video.uploadDate)) || !video.transcript.length) throw new Error('Product videos need a valid slug, YouTube ID, HTTPS thumbnail, accurate ISO upload timestamp and transcript.')
  }
  if (new Set(contentPaths).size !== contentPaths.length) throw new Error('Duplicate public content routes.')
  const template = await readFile(path.join(outputDir, 'index.html'), 'utf8')
  for (const route of contentPaths) {
    const meta = contentMetadata(route, origin)
    const tags = [
      `<title>${escape(meta.title)}</title>`,
      `<meta name="description" content="${escape(meta.description)}" />`,
      '<meta name="robots" content="index,follow,max-image-preview:large" />',
      ...[['og:title', meta.title], ['og:description', meta.description], ['og:type', meta.type], ['og:site_name', 'Jewel Studio'], ['og:url', meta.canonical], ['og:image', meta.image]].filter(([, value]) => value).map(([name, value]) => `<meta property="${name}" content="${escape(value)}" />`),
      `<meta name="twitter:card" content="${meta.image ? 'summary_large_image' : 'summary'}" />`,
      `<meta name="twitter:title" content="${escape(meta.title)}" />`,
      `<meta name="twitter:description" content="${escape(meta.description)}" />`,
      ...(meta.image ? [`<meta name="twitter:image" content="${escape(meta.image)}" />`] : []),
      ...(meta.canonical ? [`<link rel="canonical" href="${escape(meta.canonical)}" />`] : []),
      `<script id="product-content-schema" type="application/ld+json">${JSON.stringify(meta.graph).replace(/</g, '\\u003c')}</script>`,
    ].join('\n    ')
    const html = template.replace(/<title>[\s\S]*?<\/title>/, '').replace(/<meta\s+name="description"[^>]*>/, '')
      .replace('</head>', tags + '\n  </head>')
      .replace('<div id="root"></div>', `<div id="root" data-prerendered="${route}">${withBuiltAssets(renderToString(createElement(MarketingPage, { path: route })))}</div>`)
    const directory = path.join(outputDir, route)
    await mkdir(directory, { recursive: true })
    await writeFile(path.join(directory, 'index.html'), html)
  }
  const legacyDirectory = path.join(outputDir, 'learn')
  await mkdir(legacyDirectory, { recursive: true })
  await writeFile(path.join(legacyDirectory, 'index.html'), template
    .replace('</head>', '<meta name="robots" content="noindex" /></head>')
    .replace('<div id="root"></div>', '<div id="root"><a href="/explore/">Explore jewellery photography</a></div>'))
  const robots = ['User-agent: *', 'Allow: /', ...['/studio', '/wallet', '/business', '/signin', '/admin', '/error'].map(route => 'Disallow: ' + route), ...(origin ? ['Sitemap: ' + origin + '/sitemap.xml'] : [])].join('\n') + '\n'
  await writeFile(path.join(outputDir, 'robots.txt'), robots)
  if (origin) await writeFile(path.join(outputDir, 'sitemap.xml'), '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ['/', ...contentPaths].map(route => `<url><loc>${escape(origin + route)}</loc></url>`).join('') + '</urlset>\n')
  console.log(`Prerendered ${contentPaths.length} public content pages. ${origin ? 'Canonical URLs and sitemap generated.' : 'Set VITE_SITE_URL for canonical URLs and sitemap; no hostname was invented.'}`)
} finally {
  await server.close()
}
