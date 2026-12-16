import { useEffect, useState } from 'react'
import { guides, productVideos, type Guide, type ProductVideo } from './content/productContent'
import { applyContentMetadata } from './content/contentSeo'
import { HeaderNavigation } from './HeaderNavigation'
import { FooterInformationLinks, informationLinks } from './InformationLinks'
import { hasSupportContact, SupportLinks } from './Support'
import { showcasePhotos } from './homeShowcase'
import { premiumJourney } from './premiumJourney'
import { switchToAnotherAccount, useMarketingAccount } from './marketingAccount'

function ContentHeader({ path }: { path: string }) {
  const [navOpen, setNavOpen] = useState(false)
  const account = useMarketingAccount()
  return <header className="topbar site-header marketing-header">
    <a className="brand" href="/" aria-label="Jewel Studio home"><span className="brand-monogram" aria-hidden="true">J</span><span>jewel<span className="brand-light">studio</span></span></a>
    <button className="mobile-menu-toggle" type="button" aria-expanded={navOpen} aria-controls="site-navigation" onClick={() => setNavOpen(value => !value)}>{navOpen ? 'Close' : 'Menu'}</button>
    <HeaderNavigation open={navOpen} onNavigate={() => setNavOpen(false)} path={path} />
    {!(import.meta.env.DEV && import.meta.env.MODE === 'free-test' && import.meta.env.VITE_LOCAL_TEST_GUEST === 'true') &&
      (account
        ? <a className="header-signin header-account" href="/studio" title={'Signed in as ' + account.email}><span aria-hidden="true">{account.email[0].toUpperCase()}</span>My account</a>
        : <a className="header-signin" href="/signin">Sign in</a>)}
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

const premiumBenefits = [
  ['Easy to browse on a phone', 'Your photos appear in neat tiles, two to a row. Customers can filter by type, such as Rings or Earrings, and open any piece full screen.'],
  ['Favourites, no sign-up needed', 'Customers tap the heart to save pieces they like. If they sign in, their list is saved on any phone.'],
  ['Questions on WhatsApp', 'Each piece has an Ask on WhatsApp button. It opens a chat with your shop and names the piece in the message.'],
  ['One link and a QR code', 'Share your shop in WhatsApp groups, on Instagram, or print the QR code for your counter.'],
  ['Today\u2019s gold rates', 'Show your 22K and 24K rates at the top of your shop page. Change them whenever you like.'],
  ['Photos that look the same', 'Every photo in your shop is one you finished in Image Studio, so your shop looks neat and consistent.'],
]

const premiumNeeds = [
  ['A Jewel Studio account', 'Sign in with Google or email. It is the same account you use for Image Studio.'],
  ['Your email and phone checked', 'We send a code to your phone once. This keeps your shop safe and linked to you.'],
  ['A few finished photos', 'Make them in Image Studio from a simple photo of your jewellery. Adding them to your shop is free.'],
]

const premiumQuestions = [
  ['Can I use photos from my phone camera?', 'Not directly. Upload your phone photo to Image Studio first. It turns it into a clean catalog photo, which you can then add to your shop.'],
  ['Do my customers need an app or an account?', 'No. They open your link in their phone\u2019s browser. They can browse and save favourites without signing up.'],
  ['Where do customer questions go?', 'When a customer taps Ask on WhatsApp, the chat opens with the number you add in your shop details. Customers can also ask you to call them back. You will find those under Customers.'],
  ['Can I hide one piece without hiding my whole shop?', 'Yes. Open the photo in your shop photos and untick Show on my shop page. You can show it again any time.'],
  ['Can I change prices or photos later?', 'Yes, any time. Customers see the change within about a minute.'],
  ['Who can see my customers\u2019 phone numbers?', 'Only you. Customers\u2019 details are never shown on your shop page.'],
  ['What happens if my plan ends?', 'Your shop is hidden from customers, but your photos and details are kept. When you renew, your shop opens again on the same link.'],
]

function PremiumPhone() {
  return <figure className="premium-showcase premium-phone">
    <div className="premium-showcase-header"><span aria-hidden="true">A</span>Your shop name</div>
    <p className="premium-phone-rate">Today&apos;s gold rate · 22K and 24K</p>
    <ul className="premium-phone-grid" aria-label="Example catalog tiles">
      {showcasePhotos.slice(0, 4).map(photo => <li key={photo.alt}>
        <img src={photo.src} alt={photo.alt} loading="lazy" style={{ objectPosition: photo.position }} />
        <span className="premium-phone-heart" aria-hidden="true">♡</span>
      </li>)}
    </ul>
    <p className="premium-phone-bar" aria-hidden="true">Ask on WhatsApp</p>
    <figcaption>Example shop page. Photos are AI-styled examples made in Jewel Studio.</figcaption>
  </figure>
}

function PremiumContent() {
  const account = useMarketingAccount()
  const subscribe = <a className="hero-cta" href="/business/subscribe">Subscribe to Premium <span aria-hidden="true">→</span></a>
  return <>
    <section className="premium-hero" aria-labelledby="premium-title">
      <div className="premium-hero-copy">
        <p className="eyebrow">Premium Catalog for shop owners</p>
        <h1 id="premium-title">A jewellery catalog your customers will <em>love to browse</em></h1>
        <p className="premium-tagline">Get your own shop page with the photos you make in Jewel Studio. Customers open it on their phone, save the pieces they like and ask you about them on WhatsApp.</p>
        <div className="suite-actions">
          {subscribe}
          <a className="hero-link" href="#premium-how">See how it works</a>
        </div>
        <p className="premium-hero-note">Monthly plan. Pricing will be announced at launch.</p>
        {account && <p className="premium-account-line">Signed in as <strong>{account.email}</strong>. Premium will be added to this account. <button type="button" className="text-button" onClick={() => void switchToAnotherAccount()}>Use a different account</button></p>}
      </div>
      <PremiumPhone />
    </section>
    <section className="premium-benefits" aria-labelledby="premium-benefits-title">
      <p className="eyebrow">For your customers</p>
      <h2 id="premium-benefits-title">What your customers get</h2>
      <div className="premium-benefit-grid">{premiumBenefits.map(([title, text]) => <article key={title}><h3>{title}</h3><p>{text}</p></article>)}</div>
    </section>
    <section className="premium-benefits" aria-labelledby="premium-needs-title">
      <p className="eyebrow">Before you start</p>
      <h2 id="premium-needs-title">What you need</h2>
      <ol className="premium-needs">{premiumNeeds.map(([title, text]) => <li key={title}><h3>{title}</h3><p>{text}</p></li>)}</ol>
      <a className="hero-link" href="/studio">Make your first photo in Image Studio</a>
    </section>
    <section className="premium-benefits premium-how" id="premium-how" aria-labelledby="premium-how-title">
      <p className="eyebrow">Step by step</p>
      <h2 id="premium-how-title">How it works, from sign-up to your first customer</h2>
      <p className="premium-section-intro">Six short steps. We show you where you are at every step, and your shop stays hidden until you choose to make it live.</p>
      <ol className="premium-journey">{premiumJourney.map((step, index) => <li key={step.title}><span aria-hidden="true">{index + 1}</span><div><h3>{step.title}</h3><p>{step.text}</p></div></li>)}</ol>
      <div className="premium-after">
        <h3>After that</h3>
        <p>When a customer likes a piece, they tap Ask on WhatsApp and the chat comes straight to you. Customers can also ask you to call them back. You will find them under Customers in your shop menu.</p>
      </div>
    </section>
    <section className="premium-benefits premium-plan-info" aria-labelledby="premium-plan-title">
      <p className="eyebrow">The plan</p>
      <h2 id="premium-plan-title">How the Premium plan works</h2>
      <ul className="premium-plan-points">
        <li><strong>Monthly plan.</strong> Pricing will be announced at launch.</li>
        <li><strong>Making photos is separate.</strong> Image Studio photos use your credits as usual. Adding them to your shop is free.</li>
        <li><strong>You stay in control.</strong> Hide your whole shop or any single piece whenever you want.</li>
        <li><strong>Nothing is lost.</strong> If your plan ends, your shop is hidden but your photos and details are kept for when you come back.</li>
      </ul>
    </section>
    <section className="premium-benefits premium-faq" aria-labelledby="premium-faq-title">
      <p className="eyebrow">Questions</p>
      <h2 id="premium-faq-title">Common questions</h2>
      {premiumQuestions.map(([question, answer]) => <details key={question}><summary>{question}</summary><p>{answer}</p></details>)}
    </section>
    <section className="premium-final" aria-labelledby="premium-final-title">
      <h2 id="premium-final-title">Ready to open your shop?</h2>
      <p>Start Premium, add your shop details and photos, and share your link with customers.</p>
      <div className="suite-actions">
        {subscribe}
        {hasSupportContact && <SupportLinks />}
      </div>
    </section>
  </>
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
