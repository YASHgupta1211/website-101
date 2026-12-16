import { guides, productVideos } from './productContent'

export function siteOrigin(value: string) {
  if (!value.trim()) return ''
  const url = new URL(value)
  if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash || !['', '/'].includes(url.pathname)) throw new Error('VITE_SITE_URL must be an HTTPS origin without a path, query or credentials.')
  return url.origin
}

export function contentMetadata(path: string, configuredOrigin = '') {
  const origin = siteOrigin(configuredOrigin)
  const guide = guides.find(item => path === `/learn/${item.slug}/`)
  const video = productVideos.find(item => path === `/watch/${item.slug}/`)
  const premium = path === '/premium/'
  const explore = path === '/explore/'
  const name = guide?.title || video?.title || (premium ? 'Premium' : explore ? 'Explore jewellery photography' : 'About Jewel Studio')
  const description = guide?.description || video?.description || (explore
    ? 'Explore practical Jewel Studio articles and walkthroughs on preparing jewellery photos, choosing shot styles and checking image accuracy.'
    : premium
      ? 'Early access to Jewel Studio Premium is coming soon.'
      : 'Meet Jewel Studio and learn why we help jewellery sellers create studio-style photos that stay true to each piece.')
  const canonical = origin ? origin + path : ''
  const organization = { '@type': 'Organization', name: 'Jewel Studio', ...(origin ? { '@id': origin + '/#organization', url: origin + '/' } : {}) }
  const page = {
    '@type': guide ? 'Article' : video || premium ? 'WebPage' : path === '/about/' ? 'AboutPage' : 'CollectionPage',
    name, headline: name, description, inLanguage: 'en', ...(canonical ? { url: canonical, '@id': canonical + '#page' } : {}),
    ...(guide ? { author: organization, publisher: organization, datePublished: guide.published, dateModified: guide.updated ?? guide.published,
      ...(canonical ? { mainEntityOfPage: canonical, image: origin + '/images/studio-editorial.png' } : {}) } : { about: organization }),
  }
  const graph: object[] = [organization, page]
  if (canonical) {
    const parent = guide || video ? { name: 'Explore', item: origin + '/explore/' } : null
    graph.push({ '@type': 'BreadcrumbList', itemListElement: [{ name: 'Home', item: origin + '/' }, ...(parent ? [parent] : []), { name, item: canonical }].map((item, index) => ({ '@type': 'ListItem', position: index + 1, ...item })) })
  }
  if (video) graph.push({ '@type': 'VideoObject', name: video.title, description: video.description, thumbnailUrl: video.thumbnailUrl,
    uploadDate: video.uploadDate, embedUrl: 'https://www.youtube-nocookie.com/embed/' + video.youtubeId, transcript: video.transcript.join('\n'), ...(canonical ? { mainEntityOfPage: canonical } : {}) })
  return { title: path === '/about/' ? 'About Jewel Studio | Our Studio Story' : name + ' | Jewel Studio', description, canonical, image: origin ? origin + '/images/studio-editorial.png' : '', type: guide ? 'article' : video ? 'video.other' : 'website', graph: { '@context': 'https://schema.org', '@graph': graph } }
}

export function applyContentMetadata(path: string) {
  const meta = contentMetadata(path, import.meta.env.VITE_SITE_URL || '')
  document.title = meta.title
  function tag(name: string, content: string, attribute = 'name') {
    let node = document.head.querySelector<HTMLMetaElement>(`meta[${attribute}="${name}"]`)
    if (!content) { node?.remove(); return }
    if (!node) { node = document.createElement('meta'); node.setAttribute(attribute, name); document.head.append(node) }
    node.content = content
  }
  tag('description', meta.description)
  tag('robots', 'index,follow,max-image-preview:large')
  tag('og:title', meta.title, 'property'); tag('og:description', meta.description, 'property')
  tag('og:type', meta.type, 'property'); tag('og:site_name', 'Jewel Studio', 'property')
  tag('og:url', meta.canonical, 'property'); tag('og:image', meta.image, 'property')
  tag('twitter:card', meta.image ? 'summary_large_image' : 'summary')
  tag('twitter:title', meta.title); tag('twitter:description', meta.description); tag('twitter:image', meta.image)
  let canonical = document.head.querySelector<HTMLLinkElement>('link[rel=canonical]')
  if (meta.canonical) {
    if (!canonical) { canonical = document.createElement('link'); canonical.rel = 'canonical'; document.head.append(canonical) }
    canonical.href = meta.canonical
  } else canonical?.remove()
  let schema = document.getElementById('product-content-schema')
  if (!schema) { schema = document.createElement('script'); schema.id = 'product-content-schema'; schema.setAttribute('type', 'application/ld+json'); document.head.append(schema) }
  schema.textContent = JSON.stringify(meta.graph).replace(/</g, '\\u003c')
}
