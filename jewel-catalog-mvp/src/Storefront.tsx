import { type CSSProperties, useEffect, useRef, useState } from 'react'
import { apiFetch, API_URL } from './api'
import { useAuth, type Shop } from './AuthContext'
import { PhoneVerification } from './PhoneVerification'
import { publicCatalog, suiteRequest, type Customer, type Callback, type Collection } from './suiteApi'
import { indiaDate } from './shopDate'
import { sharedDemoMode } from './firebase'
import { ShopBrandImage, useOwnerShopPhoto } from './ShopPhoto'
import { FooterInformationLinks } from './InformationLinks'

type Item = { id: string; name: string; category: string; price: string | null; published?: boolean }
type Catalog = { shop: Shop; products: Item[]; collections: { id: string; name: string }[]; collection: { id: string; name: string } | null }
type CustomerState = { profile: Customer | null; favourites: string[]; callbacks: Callback[] }
type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> }

function CatalogPhoto({ item, slug, preview, priority = false }: { item: Item; slug: string; preview: boolean; priority?: boolean }) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    if (!preview) return
    const controller = new AbortController()
    let objectUrl = ''
    setUrl(''); setFailed(false)
    void apiFetch('/suite/owner/products/' + item.id + '/image', { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Image unavailable')
      const blob = await response.blob()
      if (!controller.signal.aborted) { objectUrl = URL.createObjectURL(blob); setUrl(objectUrl) }
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [preview, item.id])
  if (preview && !url) return <span className="catalog-photo-placeholder" role="status">{failed ? 'Image unavailable. Reload the preview to try again.' : 'Loading your catalog image...'}</span>
  return <img src={preview ? url : `${API_URL}/suite/public/${slug}/images/${item.id}`} alt={item.name} loading={priority ? 'eager' : 'lazy'} fetchPriority={priority ? 'high' : 'auto'} />
}

export function OwnerShopPreview() {
  return <Storefront preview />
}

export function Storefront({ preview = false }: { preview?: boolean }) {
  const parts = window.location.pathname.split('/').filter(Boolean)
  const params = new URLSearchParams(window.location.search)
  const { user, logout, account } = useAuth()
  const slug = preview ? account?.shop?.slug || '' : parts[1]
  const collectionId = preview ? params.get('collection') || '' : parts[2] === 'collections' ? parts[3] : ''
  const detailId = preview ? params.get('item') || '' : parts[2] === 'items' ? parts[3] : ''
  const highlight = preview ? params.get('highlight') || '' : ''
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [category] = useState(new URLSearchParams(window.location.search).get('category') || 'All')
  const [search, setSearch] = useState('')
  const [savedOnly, setSavedOnly] = useState(false)
  const [customer, setCustomer] = useState<CustomerState | null>(null)
  const currentUid = useRef(user?.uid)
  currentUid.current = user?.uid
  const [name, setName] = useState('')
  const [consent, setConsent] = useState(false)
  const [marketing, setMarketing] = useState(false)
  const [pending, setPending] = useState<{ pid: string; kind: 'save' | 'callback' | 'profile'; key: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [install, setInstall] = useState<InstallEvent | null>(null)
  const [installHelp, setInstallHelp] = useState(false)
  const [reload, setReload] = useState(0)
  const ownerPhoto = useOwnerShopPhoto(preview ? account?.shop?.id : undefined, reload)
  const [menuOpen, setMenuOpen] = useState(false)
  const menu = useRef<HTMLDialogElement>(null)
  const menuButton = useRef<HTMLButtonElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    let controller: AbortController | undefined
    function refresh() {
      controller?.abort()
      const request = new AbortController()
      controller = request
      const data = preview ? suiteRequest<{ shop: Shop; products: Item[]; collections: Collection[] }>('/owner/catalog', undefined, 'GET', request.signal).then(owner => {
        const collection = owner.collections.find(item => item.id === collectionId)
        if (collectionId && !collection) throw new Error('This collection is not available.')
        return { ...owner, products: collection ? collection.product_ids.map(id => owner.products.find(item => item.id === id)).filter((item): item is Item => Boolean(item)) : owner.products, collection: collection || null }
      }) : publicCatalog<Catalog>(slug + (collectionId ? '?collection=' + collectionId : ''), request.signal)
      void data.then(data => {
        if (!request.signal.aborted) { setCatalog(data); setError('') }
      }).catch(err => { if (!request.signal.aborted) { setCatalog(null); setError(err.message) } })
    }
    const whenVisible = () => { if (document.visibilityState === 'visible') refresh() }
    refresh()
    const interval = setInterval(whenVisible, 60_000)
    window.addEventListener('focus', whenVisible)
    document.addEventListener('visibilitychange', whenVisible)
    return () => { controller?.abort(); clearInterval(interval); window.removeEventListener('focus', whenVisible); document.removeEventListener('visibilitychange', whenVisible) }
  }, [slug, collectionId, reload, preview, preview ? user?.uid : undefined])
  useEffect(() => {
    if (!preview || !catalog || !highlight) return
    const frame = requestAnimationFrame(() => document.getElementById('piece-' + highlight)?.scrollIntoView({ block: 'center' }))
    return () => cancelAnimationFrame(frame)
  }, [preview, catalog?.shop.id, highlight])
  useEffect(() => {
    if (menuOpen && !menu.current?.open) menu.current?.showModal()
    else if (!menuOpen && menu.current?.open) menu.current.close()
    if (!menuOpen) return
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = overflow }
  }, [menuOpen])
  useEffect(() => {
    setCustomer(null)
    if (!preview && user && (user.phoneNumber || sharedDemoMode)) void loadCustomer().catch(err => setMessage(err.message))
  }, [user?.uid, user?.phoneNumber, slug, preview])
  async function loadCustomer() {
    const expectedUid = user?.uid
    const state = await suiteRequest<CustomerState>('/customer/' + slug + '/me')
    if (currentUid.current !== expectedUid) return state
    setCustomer(state)
    if (state.profile) { setName(state.profile.name); setMarketing(state.profile.marketing) }
    return state
  }
  useEffect(() => {
    if (!pending || !dialog.current) return
    dialog.current.showModal()
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { dialog.current?.close(); document.body.style.overflow = overflow }
  }, [pending])
  useEffect(() => {
    if (!catalog) return
    const previousTitle = document.title
    if (preview) {
      document.title = 'Private preview | ' + catalog.shop.name
      return () => { document.title = previousTitle }
    }
    document.title = catalog.shop.name + ' | Jewellery catalog'
    const manifest = document.createElement('link'); manifest.rel = 'manifest'; manifest.href = `${API_URL}/suite/public/${slug}/manifest.webmanifest`
    const icon = document.createElement('link'); icon.rel = 'apple-touch-icon'; icon.href = `${API_URL}/suite/public/${slug}/icon/192.png`
    const theme = document.createElement('meta'); theme.name = 'theme-color'; theme.content = catalog.shop.colour
    document.head.append(manifest, icon, theme)
    if ('serviceWorker' in navigator) void navigator.serviceWorker.register('/shop-sw.js', { scope: '/shop/' }).catch(() => setInstallHelp(true))
    const onInstall = (event: Event) => { event.preventDefault(); setInstall(event as InstallEvent) }
    const installed = () => { setInstall(null); setMessage('Shop app added. Open it from your home screen.') }
    window.addEventListener('beforeinstallprompt', onInstall)
    window.addEventListener('appinstalled', installed)
    return () => { manifest.remove(); icon.remove(); theme.remove(); document.title = previousTitle; window.removeEventListener('beforeinstallprompt', onInstall); window.removeEventListener('appinstalled', installed) }
  }, [catalog?.shop.id, slug, preview])
  async function act(action: NonNullable<typeof pending>) {
    if (busy || preview) return
    if (!(user && (user.phoneNumber || sharedDemoMode)) || !customer?.profile) { setConsent(false); setPending(action); return }
    setBusy(true); setMessage('')
    try { await perform(action); setPending(null) } catch (err) { setMessage((err as Error).message) } finally { setBusy(false) }
  }
  async function perform(action: NonNullable<typeof pending>) {
    if (action.kind === 'profile') {
      setMessage('Your details and contact choices have been updated.')
    } else if (action.kind === 'save') {
      const removing = customer?.favourites.includes(action.pid)
      await suiteRequest(`/customer/${slug}/favourites/${action.pid}`, undefined, removing ? 'DELETE' : 'PUT')
      setMessage(removing ? 'Removed from your favourites.' : 'Saved to your favourites.')
    } else {
      await suiteRequest(`/customer/${slug}/callbacks/${action.pid}`, { request_key: action.key })
      setMessage('Callback requested. The shop can now contact you about this piece.')
    }
    await loadCustomer()
  }
  async function finishSignup() {
    if (!pending || busy) return
    setBusy(true); setMessage('')
    try {
      await suiteRequest(`/customer/${slug}/profile`, { name, consent, marketing }, 'PUT')
      await perform(pending)
      setPending(null)
    } catch (err) { setMessage((err as Error).message) } finally { setBusy(false) }
  }
  const selected = catalog?.products.find(item => item.id === detailId)
  const items = catalog?.products.filter(item => (category === 'All' || item.category === category) && item.name.toLowerCase().includes(search.toLowerCase()) && (!savedOnly || customer?.favourites.includes(item.id))) || []
  const base = preview ? '/business/preview' : `/shop/${slug}/`
  const itemUrl = (id: string) => preview ? base + '?item=' + encodeURIComponent(id) : base + 'items/' + id
  const collectionUrl = (id: string) => preview ? base + '?collection=' + encodeURIComponent(id) : base + 'collections/' + id
  const categories = [...new Set(catalog?.products.map(item => item.category) || [])]
  const categoryUrl = (value: string) => {
    const params = new URLSearchParams()
    if (preview && collectionId) params.set('collection', collectionId)
    if (value !== 'All') params.set('category', value)
    const path = !preview && collectionId ? collectionUrl(collectionId) : base
    const query = params.toString()
    return path + (query ? '?' + query : '') + '#catalog'
  }
  const landing = !detailId && !collectionId && category === 'All'
  const rates = catalog?.shop.gold_rates
  const freshRates = rates?.date === indiaDate()
  const rateDate = rates ? new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(rates.date + 'T12:00:00')) : ''
  const price = (value: string) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(Number(value))
  const details = catalog?.shop.details
  const shopName = catalog?.shop.name || 'Jewellery catalog'
  const shopPhoto = preview ? ownerPhoto?.url : catalog && `${API_URL}/suite/public/${encodeURIComponent(slug)}/photo`
  return <main className="storefront" style={{ '--shop-colour': catalog?.shop.colour || '#516343' } as CSSProperties}>
    {preview && <aside className="vendor-preview-banner"><span><strong>Private preview</strong> &middot; Drafts are visible only to you</span><a href="/business/catalog">Manage catalog</a></aside>}
    <header className="shop-header">
      <div className="shop-header-main">
        <button ref={menuButton} type="button" className="shop-menu-toggle" aria-label="Browse jewellery categories" aria-expanded={menuOpen} aria-controls="shop-category-menu" aria-haspopup="dialog" disabled={!catalog} onClick={() => setMenuOpen(true)}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M3 12h18M3 18h18" /></svg></button>
        <a href={base} className="shop-brand"><ShopBrandImage key={shopPhoto} name={shopName} src={shopPhoto || undefined} />{shopName}</a>
      </div>
      {!preview && <div className="suite-actions"><button className="secondary-button" onClick={() => { if (install) void install.prompt().then(() => install.userChoice).then(() => setInstall(null)).catch(() => setInstallHelp(true)); else setInstallHelp(value => !value) }}>Add shop app</button>{customer?.profile && <button className="text-button" onClick={() => { setConsent(false); setPending({ pid: '', kind: 'profile', key: crypto.randomUUID() }) }}>My details</button>}{user && <button className="text-button" onClick={() => void logout(base)}>Sign out</button>}</div>}
    </header>
    <dialog id="shop-category-menu" ref={menu} className="shop-category-menu" aria-labelledby="shop-menu-title" onCancel={() => setMenuOpen(false)} onClose={() => { setMenuOpen(false); menuButton.current?.focus() }}>
      <div className="shop-menu-heading"><div><p className="eyebrow">EXPLORE THE SHOP</p><h2 id="shop-menu-title">{catalog?.shop.name}</h2></div><button type="button" className="shop-menu-toggle" aria-label="Close categories" onClick={() => setMenuOpen(false)}>×</button></div>
      <nav aria-label="Shop categories"><a href={base}>Shop home<span aria-hidden="true">↗</span></a><a href={categoryUrl('All')}>All jewellery<span>{catalog?.products.length || 0}</span></a>{categories.map(value => <a key={value} href={categoryUrl(value)} aria-current={category === value ? 'page' : undefined}>{value}<span>{catalog?.products.filter(item => item.category === value).length}</span></a>)}</nav>
      {categories.length === 0 && <p>New pieces are on their way. Check back soon.</p>}<a className="shop-menu-details" href={base + '#shop-details'}>Visit & contact the shop</a>
    </dialog>
    {installHelp && <aside className="install-help"><strong>Keep this shop on your home screen</strong><p>Android: open your browser menu and choose “Install app” or “Add to Home screen”. iPhone: open this page in Safari, tap Share, then “Add to Home Screen”. You can also keep browsing here.</p></aside>}
    {error && <div className="panel" role="alert"><p>{error}</p><button className="secondary-button" onClick={() => setReload(value => value + 1)}>Try again</button></div>}
    {!catalog && !error && <p role="status">Opening the shop...</p>}
    {catalog && <>
      {landing ? <>
        <section className="shop-welcome" aria-labelledby="shop-welcome-title"><div className="shop-welcome-copy"><h1 id="shop-welcome-title">Welcome to<br /><em>{catalog.shop.name}.</em></h1>{details?.description && <p>{details.description}</p>}<div className="suite-actions"><a className="primary-button shop-browse-link" href="#catalog">Explore our jewellery <span aria-hidden="true">↗</span></a><a className="hero-link" href="#shop-details">Visit our shop</a></div><div className="shop-welcome-note"><span aria-hidden="true">✧</span><p>Browse at your own pace.<br />Save what you love. Ask us about any piece.</p></div></div>
          <div className="shop-welcome-visual">{catalog.products.length > 0 ? <><a className="shop-featured-photo" href={itemUrl(catalog.products[0].id)}><CatalogPhoto item={catalog.products[0]} slug={slug} preview={preview} priority /></a>{catalog.products[1] && <a className="shop-inset-photo" href={itemUrl(catalog.products[1].id)}><CatalogPhoto item={catalog.products[1]} slug={slug} preview={preview} /><span>Made for your moments</span></a>}</> : <div className="shop-coming-soon"><span aria-hidden="true">◇</span><p>A collection worth waiting for.</p><small>Our first pieces will be here soon.</small></div>}</div>
        </section>

        {categories.length > 0 && <section className="shop-category-section" aria-labelledby="shop-categories-title"><div className="shop-section-heading"><div><h2 id="shop-categories-title">Browse by category</h2></div><a className="hero-link" href="#catalog">See all pieces</a></div><div className="shop-category-grid">{categories.map(value => { const entries = catalog.products.filter(item => item.category === value); return <a key={value} href={categoryUrl(value)}><div><CatalogPhoto item={entries[0]} slug={slug} preview={preview} /></div><span><strong>{value}</strong><small>{entries.length} {entries.length === 1 ? 'piece' : 'pieces'} <span aria-hidden="true">↗</span></small></span></a> })}</div></section>}
        <section className={`shop-gold-board ${rates && !freshRates ? 'shop-gold-older' : ''}`} aria-labelledby="shop-gold-title"><div><p className="eyebrow">FROM YOUR JEWELLER</p><h2 id="shop-gold-title">{freshRates ? "Today's gold rates" : 'Shop gold rates'}</h2><p>{rates ? `Rates for ${rateDate} · Set by ${catalog.shop.name}` : 'Ask us for the latest gold rates.'}</p></div>{rates ? <><div className="shop-gold-values">{rates.rate_22k && <div><span>22K GOLD</span><strong>{price(rates.rate_22k)}</strong><small>per gram</small></div>}{rates.rate_24k && <div><span>24K GOLD</span><strong>{price(rates.rate_24k)}</strong><small>per gram</small></div>}</div><p className="shop-gold-note">{freshRates ? 'Shop-entered rates. Confirm the final price with us.' : 'Not updated today. Please confirm the latest rate with the shop.'}</p></> : <p className="shop-gold-note">Rates appear here when the shop updates them.</p>}</section>
      </> : detailId ? <div className="storefront-back"><a href={base + '#catalog'}>&larr; Back to jewellery</a></div> : null}
      {message && <p className="shop-feedback" role="status">{message}</p>}
      {detailId ? selected ? <article className="product-detail"><CatalogPhoto item={selected} slug={slug} preview={preview} priority /><div><p>{selected.category}</p><h1>{selected.name}</h1><p>{selected.price === null ? 'Ask for price' : `₹${Number(selected.price).toLocaleString('en-IN')}`}</p><button disabled={busy || preview} className="secondary-button" onClick={() => void act({ pid: selected.id, kind: 'save', key: crypto.randomUUID() })}>{customer?.favourites.includes(selected.id) ? 'Remove favourite' : 'Save favourite'}</button><button className="primary-button" disabled={busy || preview || customer?.callbacks.some(c => c.product_id === selected.id && c.status !== 'Closed')} onClick={() => void act({ pid: selected.id, kind: 'callback', key: crypto.randomUUID() })}>{customer?.callbacks.some(c => c.product_id === selected.id && c.status !== 'Closed') ? 'Callback requested' : 'Ask for a callback'}</button><a href={base}>Back to all jewellery</a></div></article> : <p>This piece is not available. <a href={base}>See the full catalog</a></p> : <section id="catalog" className="shop-catalog-section" aria-labelledby="shop-catalog-heading">
        <div className="shop-catalog-heading">
          {!landing && <a href={base}>&larr; Shop home</a>}
          <div><h2 id="shop-catalog-heading">{category === 'All' ? catalog.collection?.name || 'All jewellery' : category}</h2><span className="shop-piece-count">{items.length} {items.length === 1 ? 'piece' : 'pieces'}</span></div>
        </div>
        <div className="shop-catalog-navigation">
          {catalog.collections.length > 0 && <nav className="collection-links" aria-label="Collections"><span>Collections</span><a href={base + '#catalog'} aria-current={!collectionId ? 'page' : undefined}>All jewellery</a>{catalog.collections.map(c => <a key={c.id} href={collectionUrl(c.id) + '#catalog'} aria-current={collectionId === c.id ? 'page' : undefined}>{c.name}</a>)}</nav>}
          {categories.length > 0 && <nav className="shop-category-links" aria-label="Filter by category"><a href={categoryUrl('All')} aria-current={category === 'All' ? 'page' : undefined}>All</a>{categories.map(value => <a key={value} href={categoryUrl(value)} aria-current={category === value ? 'page' : undefined}>{value}</a>)}</nav>}
        </div>
        <div className="catalog-filters"><label>Search jewellery<input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Search by name" /></label>{!preview && <label className="consent-line"><input type="checkbox" checked={savedOnly} onChange={event => setSavedOnly(event.target.checked)} /><span>My favourites</span></label>}</div>
        {savedOnly && !user?.phoneNumber && <p>Save a piece to create your favourites with a verified phone number.</p>}
        <div className="store-product-grid">{items.map(item => {
          const saved = Boolean(customer?.favourites.includes(item.id))
          return <article key={item.id} id={'piece-' + item.id} className={preview && highlight === item.id ? 'catalog-highlight' : undefined}>
            <a className="store-product-link" href={itemUrl(item.id)}>
              <div className="store-product-image"><CatalogPhoto item={item} slug={slug} preview={preview} /></div>
              <div className="store-product-info">
                <h3>{item.name}</h3>
                <p>{item.price === null ? 'Ask for price' : price(item.price)}</p>
                {preview && !item.published && <span className="catalog-publication-badge">Draft &middot; only visible to you</span>}
              </div>
            </a>
            {!preview && <button className="store-favourite" type="button" aria-label={saved ? 'Remove ' + item.name + ' from favourites' : 'Save ' + item.name + ' to favourites'} aria-pressed={saved} disabled={busy} onClick={() => void act({ pid: item.id, kind: 'save', key: crypto.randomUUID() })}><span aria-hidden="true">{saved ? '\u2665' : '\u2661'}</span></button>}
          </article>
        })}</div>
        {items.length === 0 && <div className="shop-empty"><h3>{catalog.products.length ? 'No pieces found' : 'Our collection is coming soon'}</h3><p>{catalog.products.length ? 'Try a different search or category.' : 'Please check back soon.'}</p></div>}
      </section>}
      <section id="shop-details" className="shop-visit" aria-labelledby="shop-visit-title"><div><p className="eyebrow">WE WOULD LOVE TO SEE YOU</p><h2 id="shop-visit-title">Visit {catalog.shop.name}.</h2><p>See a piece up close, try it on, and find your perfect fit.</p></div><div className="shop-visit-details">{details?.address && <div><h3>Find us</h3><address>{details.address}</address></div>}{details?.opening_hours && <div><h3>Opening hours</h3><p>{details.opening_hours}</p></div>}{details?.contact_phone && <div><h3>Talk to us</h3><a href={'tel:' + details.contact_phone}>{details.contact_phone}</a></div>}{!details?.address && !details?.opening_hours && !details?.contact_phone && <p>Open any piece to request a callback from the shop.</p>}</div></section>
      <dialog className="profile-dialog" ref={dialog} aria-labelledby="customer-signup-title" onClose={() => setPending(null)}><div className="profile-dialog-heading"><h2 id="customer-signup-title">Keep in touch with {catalog.shop.name}</h2><button className="text-button" onClick={() => setPending(null)}>Cancel</button></div><p>Verify your phone to {pending?.kind === 'callback' ? 'request a callback about this piece' : pending?.kind === 'profile' ? 'update your contact choices' : 'save your favourite pieces'}. Browsing is always open.</p><PhoneVerification />{user && (user.phoneNumber || sharedDemoMode) && <div className="suite-form"><label>Your name<input value={name} maxLength={80} onChange={event => setName(event.target.value)} /></label><label className="consent-line"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} /><span>{sharedDemoMode ? "Save these test choices in this demo shop. No real contact details are shared and no callback is sent." : <>I agree to share my name and verified number with {catalog.shop.name} and Jewel Studio to manage my saved pieces and enquiries. The shop will call only when I request it.</>}</span></label><label className="consent-line"><input type="checkbox" checked={marketing} onChange={event => setMarketing(event.target.checked)} /><span>Optional: this shop may contact me with offers and new collections.</span></label><button className="primary-button" disabled={busy || !consent || !name.trim()} onClick={() => void finishSignup()}>{busy ? 'Saving...' : pending?.kind === 'callback' ? 'Confirm callback request' : pending?.kind === 'profile' ? 'Save my details' : 'Save favourite'}</button></div>}{message && <p role="status">{message}</p>}</dialog>
    </>}
    <footer className="shop-footer"><span>Powered by Jewel Studio</span><FooterInformationLinks /></footer>
  </main>
}
