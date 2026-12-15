import {
  useEffect,
  lazy,
  Suspense,
  useRef,
  useState,
} from 'react'
import { SiteHeader, SiteFooter } from './SiteChrome'
import { useAuth } from './AuthContext'
import { AuthPage } from './AuthPage'
import { StudioPage } from './StudioPage'
import { WalletPage, PlansPage, PlansSection } from './WalletPage'
import { AccountAccessNotice } from './AccountAccessNotice'
import { StudioVerification } from './StudioVerification'
import { localTestGuest, pilotEmailOnly } from './firebase'
import { bridalGarden, pendantColours, payalLooks, payalSource, photoComparisons, showcasePhotos } from './homeShowcase'
import originalBridalGarden from './assets/home-showcase/original-bridal-garden.webp'
import { PurchasePolicy, SupportLinks } from './Support'
const BusinessPage = lazy(() => import('./BusinessPage').then(module => ({ default: module.BusinessPage })))
const Storefront = lazy(() => import('./Storefront').then(module => ({ default: module.Storefront })))
function BusinessView() { return <Suspense fallback={<main className="app-shell"><p role="status">Opening your shop tools...</p><SiteFooter /></main>}><BusinessPage /></Suspense> }

const SIGNED_IN_NAVIGATION_PATHS = new Set(['/', '/studio', '/studio/requests', '/studio/failed', '/wallet', '/privacy', '/refunds'])

function routePath(pathname: string) {
  return pathname.replace(/\/+$/, '') || '/'
}

function showcaseOffset(track: HTMLUListElement, index: number) {
  return track.children[index].getBoundingClientRect().left - track.children[0].getBoundingClientRect().left
}

function scrollShowcase(viewport: HTMLDivElement, left: number) {
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  viewport.scrollTo({ left, behavior: reduceMotion ? 'instant' : 'smooth' })
}

function HomeSlideshow() {
  const slideshow = useRef<HTMLDivElement>(null)
  const viewport = useRef<HTMLDivElement>(null)
  const track = useRef<HTMLUListElement>(null)
  const hovering = useRef(false)
  const motion = useRef<{ sync: () => void; hold: () => void }>(null)

  useEffect(() => {
    const root = slideshow.current
    const scroller = viewport.current
    const rail = track.current
    if (!root || !scroller || !rail) return

    const preference = window.matchMedia('(prefers-reduced-motion: reduce)')
    let visible = false
    let resumeTimer = 0
    let animation: Animation | undefined
    let loopWidth = showcaseOffset(rail, showcasePhotos.length)
    // Keep a copy on either side so any original can be centered, including the first and last.
    scroller.scrollLeft = loopWidth

    const stop = (distance = loopWidth) => {
      if (!animation) return
      const progress = animation.effect?.getComputedTiming().progress ?? 0
      animation.cancel()
      animation = undefined
      // Keep the same photo in view when handing control back to native scrolling.
      scroller.scrollLeft = (1 + progress) * distance
    }

    const sync = () => {
      const focused = document.activeElement
      const keyboardFocus = focused?.matches(':focus-visible') && root.contains(focused)
      if (!visible || !loopWidth || preference.matches || document.hidden || hovering.current || keyboardFocus || resumeTimer) {
        stop()
        return
      }
      if (animation) return

      const offset = scroller.scrollLeft % loopWidth
      scroller.scrollLeft = loopWidth
      animation = rail.animate(
        [{ transform: 'translate3d(0, 0, 0)' }, { transform: `translate3d(${-loopWidth}px, 0, 0)` }],
        { duration: loopWidth / 0.045, iterations: Infinity, easing: 'linear' },
      )
      animation.currentTime = offset / 0.045
    }

    motion.current = {
      sync,
      hold() {
        window.clearTimeout(resumeTimer)
        stop()
        resumeTimer = window.setTimeout(() => { resumeTimer = 0; sync() }, 3500)
      },
    }

    const intersection = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting
      sync()
    })
    const resize = new ResizeObserver(() => {
      const width = showcaseOffset(rail, showcasePhotos.length)
      if (Math.abs(width - loopWidth) < 0.1) return
      stop(width)
      loopWidth = width
      sync()
    })
    intersection.observe(scroller)
    resize.observe(scroller)
    preference.addEventListener('change', sync)
    document.addEventListener('visibilitychange', sync)
    return () => {
      motion.current = null
      intersection.disconnect()
      resize.disconnect()
      preference.removeEventListener('change', sync)
      document.removeEventListener('visibilitychange', sync)
      window.clearTimeout(resumeTimer)
      animation?.cancel()
    }
  }, [])

  function pauseAfterInteraction() {
    motion.current?.hold()
  }

  function move(offset: number) {
    const scroller = viewport.current
    const rail = track.current
    if (!scroller || !rail) return
    pauseAfterInteraction()
    const step = showcaseOffset(rail, 1)
    const loopWidth = showcaseOffset(rail, showcasePhotos.length)
    if (step <= 0 || loopWidth <= 0) return
    let start = scroller.scrollLeft % loopWidth
    if (start <= 1 && offset < 0) start = loopWidth
    if (Math.abs(scroller.scrollLeft - (loopWidth + start)) > 1) scroller.scrollLeft = loopWidth + start
    const target = offset < 0 ? Math.ceil((start - 1) / step) - 1 : Math.floor((start + 1) / step) + 1
    scrollShowcase(scroller, loopWidth + target * step)
  }

  function centerPhoto(photo: HTMLElement) {
    const scroller = viewport.current
    const rail = track.current
    if (!scroller || !rail) return
    pauseAfterInteraction()

    const photoBounds = photo.getBoundingClientRect()
    const viewportBounds = scroller.getBoundingClientRect()
    const target = scroller.scrollLeft + (photoBounds.left - viewportBounds.left) + (photoBounds.width - scroller.clientWidth) / 2
    // If a copy is at an outer edge, shift to the equivalent position in the next copy.
    const loopWidth = showcaseOffset(rail, showcasePhotos.length)
    const max = scroller.scrollWidth - scroller.clientWidth
    const shift = target < 0 ? loopWidth : target > max ? -loopWidth : 0
    if (shift) scroller.scrollTo({ left: scroller.scrollLeft + shift, behavior: 'instant' })
    scrollShowcase(scroller, target + shift)
  }

  return (
    <div className="home-slideshow" ref={slideshow} role="region" aria-label="AI-styled jewellery examples" aria-roledescription="carousel"
      onFocus={() => motion.current?.sync()} onBlur={() => queueMicrotask(() => motion.current?.sync())}
      onPointerEnter={event => { if (event.pointerType === 'mouse') { hovering.current = true; motion.current?.sync() } }}
      onPointerLeave={event => { if (event.pointerType === 'mouse') { hovering.current = false; motion.current?.sync() } }}>
      <div className="home-slide-viewport" ref={viewport} tabIndex={0} role="group" aria-label="Jewellery photos"
        onPointerDown={pauseAfterInteraction} onPointerUp={pauseAfterInteraction} onPointerCancel={pauseAfterInteraction} onWheel={pauseAfterInteraction}>
        <ul className="home-slide-track" ref={track}>
          {[...showcasePhotos, ...showcasePhotos, ...showcasePhotos].map(({ label, src, preview, alt, position }, index) => {
            const isCopy = index < showcasePhotos.length || index >= 2 * showcasePhotos.length
            const photo = (
              <img src={src} alt={isCopy ? '' : alt} style={{ objectPosition: position }} draggable={false}
                loading="eager" fetchPriority={index === 0 ? 'high' : index < 3 ? 'auto' : 'low'}
                onError={event => {
                  const photo = event.currentTarget
                  if (photo.getAttribute('src') !== preview) photo.src = preview
                }} />
            )
            return <li key={index} className="home-slide-image" aria-hidden={isCopy || undefined}
              onClick={event => centerPhoto(event.currentTarget)}>
              {isCopy ? photo : <button type="button" className="home-slide-select" aria-label={`Center photo: ${label}. ${alt}`}>{photo}</button>}
              <span className="home-slide-label" aria-hidden="true">{label}</span>
            </li>
          })}
        </ul>
      </div>
      <div className="app-shell home-slide-controls">
        <div>
          <button type="button" onClick={() => move(-1)} aria-label="Previous photo">←</button>
          <button type="button" onClick={() => move(1)} aria-label="Next photo">→</button>
        </div>
      </div>
    </div>
  )
}

function LandingPage() {
  useEffect(() => {
    function focusSection(hash: string, smooth: boolean) {
      const section = document.getElementById(hash.slice(1))
      if (!section) return
      section.focus({ preventScroll: true })
      const behavior = smooth && !window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'smooth' : 'instant'
      if (hash === '#plans') {
        const target = section.querySelector('.plans-intro') || section
        const headerHeight = document.querySelector('.site-header')?.getBoundingClientRect().height || 0
        window.scrollTo({ top: Math.max(0, window.scrollY + target.getBoundingClientRect().top - headerHeight - 16), behavior })
      } else {
        section.scrollIntoView({ block: section.offsetHeight > window.innerHeight - 60 ? 'start' : 'center', behavior })
      }
    }
    function navigate(event: MouseEvent) {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      const anchor = (event.target as Element).closest('a')
      if (!anchor || anchor.target || anchor.hasAttribute('download')) return
      const url = new URL(anchor.href)
      if (url.origin !== window.location.origin || url.pathname !== '/' || !url.hash || !document.getElementById(url.hash.slice(1))) return
      event.preventDefault()
      window.history.pushState(null, '', url.hash)
      window.dispatchEvent(new Event('jewel-section-change'))
      focusSection(url.hash, true)
    }
    const onHash = () => focusSection(window.location.hash, false)
    const frame = requestAnimationFrame(onHash)
    document.addEventListener('click', navigate)
    window.addEventListener('hashchange', onHash)
    window.addEventListener('popstate', onHash)
    return () => { cancelAnimationFrame(frame); document.removeEventListener('click', navigate); window.removeEventListener('hashchange', onHash); window.removeEventListener('popstate', onHash) }
  }, [])
  return (
    <main className="landing-page">
      <div className="app-shell landing-header"><SiteHeader /></div>
      <section className="home-hero" id="top" tabIndex={-1} aria-labelledby="home-heading">
        <div className="app-shell home-hero-intro">
          <h1 id="home-heading">Your jewellery.<br /><em>Studio look.</em></h1>
        </div>
        <HomeSlideshow />
      </section>
      <div className="app-shell landing-sections">
      <section className="process-section" id="how-it-works" tabIndex={-1} aria-labelledby="process-heading">
        <div className="process-heading"><p className="eyebrow">HOW IT WORKS</p><h2 id="process-heading">Create studio-quality images in 3 simple steps.</h2></div>
        <ol className="process-cards">
          <li>
            <div className="process-visual">
              <img className="process-example-photo process-original-photo" src={originalBridalGarden} alt="Bridal necklace, earring, and headpiece laid out on dark stone" loading="lazy" />
            </div>
            <div className="process-copy">
              <span className="process-number" aria-hidden="true">01</span>
              <div><h3>Upload your photo</h3><p>Choose a clear photo of your jewellery.</p></div>
            </div>
          </li>
          <li className="process-look">
            <div className="process-copy">
              <span className="process-number" aria-hidden="true">02</span>
              <div><h3>Choose your looks</h3><p>Pick several looks at once and add an extra wish.</p></div>
            </div>
            <div className="process-visual process-choices">
              <div className="process-choice-art" aria-hidden="true" />
              <ul className="process-choice-tiles" role="list" aria-label="Example image choices">
                <li>Female model</li>
                <li>Age 20-30</li>
                <li>Indian Bridal</li>
                <li>Catalogue 3:4</li>
                <li className="is-wish">+ Extra wish: a palace garden</li>
              </ul>
            </div>
          </li>
          <li>
            <div className="process-visual">
              <img className="process-example-photo process-result-photo" src={bridalGarden} alt="The bridal jewellery worn with a green outfit in a garden" loading="lazy" />
            </div>
            <div className="process-copy">
              <span className="process-number" aria-hidden="true">03</span>
              <div><h3>Download and share</h3><p>Download high-quality images and share them anywhere.</p></div>
            </div>
          </li>
        </ol>
        <div className="process-bottom"><a className="hero-cta" href="/studio">Try it with your photo</a></div>
      </section>
      <section className="explore-section example-pairs-section" id="gallery" tabIndex={-1} aria-labelledby="gallery-heading">
        <div className="section-heading"><div><h2 id="gallery-heading">Sample creations by our customers</h2></div><a className="hero-link" href="/studio">Try it with your photo</a></div>
        <div className="example-pair-grid">{photoComparisons.map(photo => (
          <article className={photo.results.length > 1 ? 'example-pair is-wide' : 'example-pair'} key={photo.title + photo.look}>
            <div className="example-pair-images">
              <figure className="example-pair-original"><img src={photo.original} alt={photo.originalAlt} loading="lazy" style={photo.originalPosition ? { objectPosition: photo.originalPosition } : undefined} /><figcaption>Your photo</figcaption></figure>
              <span className="example-pair-arrow" aria-hidden="true">→</span>
              {photo.results.map(result => (
                <figure className="example-pair-result" key={result.src}><img src={result.src} alt={result.alt} loading="lazy" style={result.position ? { objectPosition: result.position } : undefined} /><figcaption>{result.label ?? 'Jewel Studio'}</figcaption></figure>
              ))}
            </div>
            <h3>{photo.title}</h3>
            <p>{photo.look}</p>
          </article>
        ))}</div>
      </section>
      <section className="explore-section looks-section" aria-labelledby="looks-heading">
        <div className="section-heading"><div><h2 id="looks-heading">One photo. Many looks.</h2></div><a className="hero-link" href="/studio">Try it with your photo</a></div>
        <p className="reference-gallery-note">Choose multiple backgrounds, outfits and settings. Here is a silver payal styled in three ways.</p>
        <div className="looks-flow">
          <figure className="looks-source"><img src={payalSource.src} alt={payalSource.alt} loading="lazy" /><figcaption>Uploaded photo</figcaption></figure>
          <span className="looks-flow-arrow" aria-hidden="true">→</span>
          <ul className="looks-grid" role="list" aria-label="Looks made from the uploaded photo">{payalLooks.map(look => <li key={look.label}><figure>
            <img src={look.src} alt={look.alt} loading="lazy" />
            <figcaption>
              <span className="look-name">{look.label}</span>
              <span className="look-detail">{look.detail}</span>
              <span className="look-wish"><span>Extra wish</span>“{look.wish}”</span>
            </figcaption>
          </figure></li>)}</ul>
        </div>
        <aside className="extra-wishes gallery-wishes" aria-labelledby="gallery-wishes-title">
          <div><p className="eyebrow">Create like an artist</p><h3 id="gallery-wishes-title">Extra wishes, in your own words</h3><p>Describe the outfit, colours, pose or setting you imagine, and Jewel Studio styles the shot around it. Each payal look above was made with one.</p></div>
          <a className="hero-link" href="/studio">Try it in Studio</a>
        </aside>
        <div className="colour-swap">
          <div className="colour-swap-images">{pendantColours.map(photo => <img key={photo.alt} src={photo.src} alt={photo.alt} loading="lazy" />)}</div>
          <div className="colour-swap-copy">
            <p className="eyebrow">Set the mood</p>
            <h3>Pick outfit colours that suit the piece</h3>
            <p>A Ganesha pendant with plum silk, and a heart pendant with a teal sari. Choose colours that flatter your jewellery and appeal to your customers.</p>
          </div>
        </div>
      </section>
      <PlansSection />
      <section className="pilot-section" id="access" aria-labelledby="access-heading"><div><p className="eyebrow">EARLY ACCESS</p><h2 id="access-heading">Try your first photo</h2><p>Sign in to upload a jewellery photo and choose a look.</p></div><a className="hero-cta" href="/studio">Create image</a></section>
      <SiteFooter showCreateLink={false} />
      </div>
    </main>
  )
}

function PrivacyPage() {
  return <main className="app-shell"><SiteHeader /><article className="privacy-page">
    <p className="eyebrow">JEWEL STUDIO PREVIEW</p><h1>Your photos and account</h1>
    <h2>What we store</h2><p>Your account profile, jewelry photos, styling preferences, request status, and your results are used to provide your workspace. Firebase handles sign-in. The backend uses Supabase for account records and private file storage.</p>
    <h2>Your account profile</h2><p>Your full name, city, and how you use Jewel Studio help us understand and support our users. We also ask for your business name if you choose a use other than personal. You can edit these details or add and remove an optional profile picture. Profile pictures are stored privately.</p>
    <h2>Image processing</h2><p>Test previews assemble an image brief. When you create an image, your photo and styling choices are sent to our image provider to check the jewellery and create your result.</p>
    <h2>Access and deletion</h2><p>Your photos and results stay in your signed-in account until you delete them. Open a creation in Recent creations and choose Delete creation to remove it. Private-file cleanup runs periodically while the service is active. Shared files remain available to other creations that still use them.</p>
    <h2>Backups and demos</h2><p>Temporary demo workspaces expire separately. The studio operator manages historical imports and backup copies. For account deletion or questions about these copies, contact support.</p>
    <h2>Your shop and customer details</h2><p>Shop owners verify their email and phone number. We store their shop name, verified contact details and onboarding consent to manage the shop. Customers can browse and save favourites without signing up; those favourites stay in that browser on their device. To keep favourites with an account or request a callback, customers verify a phone and agree to share their name and number with that shop and Jewel Studio. Enquiries sent through WhatsApp go directly from the customer's own WhatsApp to the shop. Shops can see only their own customers; authorised platform administrators can see platform leads. Promotional messages require a separate optional opt-in.</p>
    <h2>Published catalogs</h2><p>Publishing a product creates a separate catalog image. Deleting an image request or its history does not remove a published catalog image. Unpublish products and collections from Catalog, or unpublish your shop from My shop, to stop new public access. Images already downloaded by someone else cannot be recalled.</p>
    <h2>Your credits and purchases</h2><p>Eligible accounts earn 2 credits for verifying their email and 3 more after completing their profile and verifying their phone. We record welcome rewards to prevent repeat claims. We keep credit activity and purchase and refund references. Razorpay handles checkout and payment details. Jewel Studio does not store card details. Deleting an image does not return a credit for a completed image.</p>
    <h2>Account deletion</h2><p>Contact support to request removal of your account or personal data. We may need to keep certain financial records for legal and accounting purposes.</p><div className="suite-actions"><SupportLinks details /></div>
    <h2>Browser storage</h2><p>Firebase uses browser storage to keep you signed in. A pending email address may be kept in the current browser tab to finish email-link sign-in.</p>
    <a className="hero-cta" href="/studio">Create an image</a>
  </article><SiteFooter /></main>
}

export default function App() {
  const { user, loading, verified, account } = useAuth()
  const [path, setPath] = useState(() => routePath(window.location.pathname))
  const focusPageHeading = useRef(false)
  const signIn = path === '/signin'
  const historyList = path === '/studio/requests' ? 'creations' : path === '/studio/failed' ? 'failed' : undefined
  const studio = (localTestGuest && signIn) || !!historyList || path === '/studio'
  const walletPage = path === '/wallet'
  const plansPage = path === '/plans'
  const admin = window.location.pathname === '/admin/leads'
  const business = /^\/business(?:\/|$)/.test(window.location.pathname) || admin
  const shopPage = window.location.pathname.startsWith('/shop/')

  useEffect(() => {
    if (!verified) return
    function navigate(event: MouseEvent) {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>('a[href]') : null
      if (!link || link.target || link.hasAttribute('download')) return
      const url = new URL(link.href)
      const current = routePath(window.location.pathname)
      const next = routePath(url.pathname)
      if (url.origin !== window.location.origin || current === next || url.search || (url.hash && next !== '/')) return
      if (!SIGNED_IN_NAVIGATION_PATHS.has(current) || !SIGNED_IN_NAVIGATION_PATHS.has(next)) return
      event.preventDefault()
      window.history.pushState(null, '', url.href)
      focusPageHeading.current = !url.hash
      setPath(next)
      if (!url.hash) window.scrollTo({ top: 0, behavior: 'instant' })
    }
    const onPop = () => setPath(routePath(window.location.pathname))
    document.addEventListener('click', navigate)
    window.addEventListener('popstate', onPop)
    return () => {
      document.removeEventListener('click', navigate)
      window.removeEventListener('popstate', onPop)
    }
  }, [verified])

  useEffect(() => {
    if (!focusPageHeading.current) return
    focusPageHeading.current = false
    const heading = document.querySelector<HTMLElement>('main h1')
    if (heading) {
      heading.tabIndex = -1
      heading.focus({ preventScroll: true })
    }
  }, [path])

  useEffect(() => {
    document.title = walletPage ? 'Your wallet | Jewel Studio' : plansPage ? 'Credit plans | Jewel Studio' : historyList === 'failed' ? 'Failed requests | Jewel Studio' : historyList ? 'Recent creations | Jewel Studio' : studio ? 'Create image | Jewel Studio' : 'Jewel Studio | Jewelry catalog photography'
  }, [studio, historyList, walletPage, plansPage])
  if (path === '/privacy') return <PrivacyPage />
  if (path === '/refunds') return <main className="app-shell"><SiteHeader /><PurchasePolicy /><SiteFooter /></main>
  if (shopPage) return <Suspense fallback={<main className="app-shell"><p role="status">Opening the shop...</p><SiteFooter /></main>}><Storefront /></Suspense>
  if (plansPage) return <PlansPage />
  if (localTestGuest && (signIn || studio || walletPage || business) && (loading || !user)) {
    return <main className="app-shell"><SiteHeader /><p role={loading ? 'status' : 'alert'}>
      {loading ? 'Opening your test workspace...' : 'The test workspace could not open.'}
      {!loading && <> <button type="button" className="text-button" onClick={() => window.location.reload()}>Try again</button></>}
    </p><SiteFooter /></main>
  }
  if ((!localTestGuest && signIn) || ((studio || walletPage || business) && (loading || !user || !verified))) return <AuthPage />
  if (business && !account) return <main className="app-shell"><SiteHeader /><AccountAccessNotice /><SiteFooter /></main>
  if (business && !(admin ? account?.admin : account?.catalog_access)) return <main className="app-shell"><SiteHeader /><section className="business-page"><h1>{admin ? 'Page unavailable' : 'Exciting things are coming soon.'}</h1><a href="/studio">Go to Image Studio</a></section><SiteFooter /></main>
  if (business) return <BusinessView />
  if ((studio || walletPage) && !account) return <main className="app-shell"><SiteHeader /><AccountAccessNotice /><SiteFooter /></main>
  if ((studio || walletPage) && !account?.studio_access) return <main className="app-shell"><SiteHeader /><div className="business-page">
    {pilotEmailOnly ? <section className="panel auth-card"><h2>Image Studio is invite-only</h2><p>Sign in with the email address on your invitation or ask the pilot organizer for access.</p></section> : <StudioVerification key={user!.uid} />}
  </div><SiteFooter /></main>
  if (walletPage) return <WalletPage key={user!.uid} />
  return studio ? <StudioPage key={user!.uid + ':' + path} list={historyList} /> : <LandingPage />
}
