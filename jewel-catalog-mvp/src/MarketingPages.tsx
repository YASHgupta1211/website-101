import { useEffect, useState } from 'react'
import { guides, productVideos, type Guide, type ProductVideo } from './content/productContent'
import { applyContentMetadata } from './content/contentSeo'
import { HeaderNavigation } from './HeaderNavigation'
import { FooterInformationLinks, informationLinks } from './InformationLinks'
import { hasSupportContact, SupportLinks } from './Support'

function ContentHeader({ path }: { path: string }) {
  const [navOpen, setNavOpen] = useState(false)
  return <header className="topbar site-header marketing-header">
    <a className="brand" href="/" aria-label="Jewel Studio home"><span className="brand-monogram" aria-hidden="true">J</span><span>jewel<span className="brand-light">studio</span></span></a>
    <button className="mobile-menu-toggle" type="button" aria-expanded={navOpen} aria-controls="site-navigation" onClick={() => setNavOpen(value => !value)}>{navOpen ? 'Close' : 'Menu'}</button>
    <HeaderNavigation open={navOpen} onNavigate={() => setNavOpen(false)} path={path} />
    {!(import.meta.env.DEV && import.meta.env.MODE === 'free-test' && import.meta.env.VITE_LOCAL_TEST_GUEST === 'true') &&
      <a className="header-signin" href="/signin">Sign in</a>}
  </header>
}

function ContentFooter() {
  return <footer className="footer content-footer">
    <a className="brand" href="/">jewel<span className="brand-light">studio</span></a>
    <FooterInformationLinks />
    <a href="/studio">Create image</a>
  </footer>
}

function GuideCards({ exclude = '' }: { exclude?: string }) {
  return <div className="content-guide-grid">{guides.filter(guide => guide.slug !== exclude).map(guide => <article className="content-guide-card" key={guide.slug}>
    <p className="eyebrow">{guide.category}</p>
    <h3><a href={`/learn/${guide.slug}/`}>{guide.title} <span aria-hidden="true">↗</span></a></h3>
    <p>{guide.description}</p>
  </article>)}</div>
}

function AboutContent() {
  return <>
    <section className="about-hero" aria-labelledby="about-title">
      <div>
        <h1 id="about-title">About Jewel Studio</h1>
        <p>We built Jewel Studio to help jewellery sellers turn a photo of their piece into studio-style images they can share with customers.</p>
        <a className="hero-link" href={informationLinks.explore.href}>Explore jewellery photography guides <span aria-hidden="true">↗</span></a>
      </div>
      <figure className="about-editorial">
        <img src="/images/studio-editorial.png" alt="Jewellery photography concept with a warm studio backdrop" fetchPriority="high" />
        <figcaption>Editorial concept artwork.</figcaption>
      </figure>
    </section>
    <section className="about-story" id="our-story" aria-labelledby="story-title">
      <div>
        <h2 id="story-title">The jewellery comes first.</h2>
        <div><p>A good photo helps a customer see what makes a piece special. We make it easy to try different looks and compare each result with the original, so you can check the details before sharing.</p></div>
      </div>
    </section>
  </>
}

function ExploreContent() {
  return <>
    <section className="content-index-hero">
      <h1>Explore jewellery <em>photography.</em></h1>
      <p>Learn how to take a clear photo, choose a look, and check the details before sharing your images.</p>
    </section>
    <section className="content-guides-section explore-articles" aria-labelledby="articles-title">
      <h2 id="articles-title">Articles</h2>
      <GuideCards />
    </section>
    <section className="content-video-section" id="videos" aria-labelledby="videos-title">
      <h2 id="videos-title">Video walkthroughs</h2>
      {productVideos.length ? <div className="content-video-grid">{productVideos.map(video => <article key={video.slug}>
        <a href={`/watch/${video.slug}/`}><img src={video.thumbnailUrl} alt="" loading="lazy" /><h3>{video.title}</h3></a>
        <p>{video.description}</p>
      </article>)}</div> : <p className="content-video-coming">Video walkthroughs are coming soon.</p>}
    </section>
  </>
}

function ExploreBreadcrumbs({ title }: { title: string }) {
  return <nav className="content-breadcrumbs" aria-label="Breadcrumb">
    <a href="/">Home</a><span aria-hidden="true">/</span>
    <a href={informationLinks.explore.href}>Explore</a><span aria-hidden="true">/</span>
    <span aria-current="page">{title}</span>
  </nav>
}

function GuideArticle({ guide }: { guide: Guide }) {
  const date = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(guide.published + 'T00:00:00Z'))
  return <>
    <ExploreBreadcrumbs title={guide.title} />
    <article className="product-guide">
      <header>
        <p className="eyebrow">{guide.category}</p>
        <h1>{guide.title}</h1>
        <p className="guide-description">{guide.description}</p>
        <p className="guide-byline">By Jewel Studio · <time dateTime={guide.published}>{date}</time></p>
      </header>
      <nav className="guide-contents" aria-label="In this guide"><strong>In this guide</strong>{guide.sections.map((section, index) => <a key={section.heading} href={`#section-${index + 1}`}>{section.heading}</a>)}</nav>
      {guide.sections.map((section, index) => <section id={`section-${index + 1}`} key={section.heading}>
        <h2>{section.heading}</h2>
        {section.paragraphs.map(paragraph => <p key={paragraph}>{paragraph}</p>)}
        {section.points && <ul>{section.points.map(point => <li key={point}>{point}</li>)}</ul>}
      </section>)}
      <aside className="guide-next-step"><h2>Try it with your jewellery</h2><a className="hero-cta" href="/studio">Open Image Studio</a></aside>
    </article>
    <section className="content-guides-section" aria-labelledby="related-guides-title"><h2 id="related-guides-title">More photography articles</h2><GuideCards exclude={guide.slug} /></section>
  </>
}

function VideoArticle({ video }: { video: ProductVideo }) {
  return <>
    <ExploreBreadcrumbs title={video.title} />
    <article className="product-video-page">
      <h1>{video.title}</h1>
      <p>{video.description}</p>
      <div className="product-video-player"><iframe title={video.title} src={`https://www.youtube-nocookie.com/embed/${video.youtubeId}`} loading="lazy" allow="encrypted-media; picture-in-picture" allowFullScreen referrerPolicy="strict-origin-when-cross-origin" /></div>
      <section><h2>Video transcript</h2>{video.transcript.map((paragraph, index) => <p key={index}>{paragraph}</p>)}</section>
      <a className="hero-link" href={informationLinks.explore.href + '#videos'}>Back to video walkthroughs</a>
    </article>
  </>
}

function PremiumContent() {
  return <section className="content-index-hero" aria-labelledby="premium-title">
    <h1 id="premium-title">Premium</h1>
    <p>{hasSupportContact ? 'Get in touch for early access.' : 'Early access is coming soon.'}</p>
    {hasSupportContact && <div className="suite-actions"><SupportLinks /></div>}
  </section>
}

export function MarketingPage({ path }: { path: string }) {
  useEffect(() => { applyContentMetadata(path) }, [path])
  const guide = guides.find(item => path === `/learn/${item.slug}/`)
  const video = productVideos.find(item => path === `/watch/${item.slug}/`)
  const premium = path === '/premium/'
  return <main className={`app-shell marketing-page${premium ? ' premium-page' : ''}`}>
    <ContentHeader path={path} />
    {premium ? <PremiumContent /> : guide ? <GuideArticle guide={guide} /> : video ? <VideoArticle video={video} /> : path === informationLinks.explore.href ? <ExploreContent /> : <AboutContent />}
    <ContentFooter />
  </main>
}
