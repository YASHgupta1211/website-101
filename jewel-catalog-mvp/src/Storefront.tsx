import { type CSSProperties, useEffect, useRef, useState } from 'react'
import { API_URL } from './api'
import { useAuth, type Shop } from './AuthContext'
import { PhoneVerification } from './PhoneVerification'
import { publicCatalog, suiteRequest, type Customer, type Callback } from './suiteApi'

type Item = { id: string; name: string; category: string; price: string | null }
type Catalog = { shop: Shop; products: Item[]; collections: { id: string; name: string }[]; collection: { id: string; name: string } | null }
type CustomerState = { profile: Customer | null; favourites: string[]; callbacks: Callback[] }
type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> }

export function Storefront() {
  const parts = window.location.pathname.split('/').filter(Boolean)
  const slug = parts[1]
  const collectionId = parts[2] === 'collections' ? parts[3] : ''
  const detailId = parts[2] === 'items' ? parts[3] : ''
  const { user, logout } = useAuth()
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [category, setCategory] = useState(new URLSearchParams(window.location.search).get('category') || 'All')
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
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    void publicCatalog<Catalog>(slug + (collectionId ? '?collection=' + collectionId : ''), controller.signal).then(data => {
      if (!controller.signal.aborted) setCatalog(data)
    }).catch(err => { if (!controller.signal.aborted) setError(err.message) })
    return () => controller.abort()
  }, [slug, collectionId, reload])
  useEffect(() => {
    setCustomer(null)
    if (user?.phoneNumber) void loadCustomer().catch(err => setMessage(err.message))
  }, [user?.uid, user?.phoneNumber, slug])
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
  }, [catalog?.shop.id, slug])
  async function act(action: NonNullable<typeof pending>) {
    if (busy) return
    if (!user?.phoneNumber || !customer?.profile) { setConsent(false); setPending(action); return }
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
  const base = `/shop/${slug}/`
  return <main className="storefront" style={{ '--shop-colour': catalog?.shop.colour || '#516343' } as CSSProperties}>
    <header className="shop-header"><a href={base} className="shop-brand"><span aria-hidden="true">{catalog?.shop.name[0] || 'J'}</span>{catalog?.shop.name || 'Jewellery catalog'}</a><div className="suite-actions"><button className="secondary-button" onClick={() => { if (install) void install.prompt().then(() => install.userChoice).then(() => setInstall(null)).catch(() => setInstallHelp(true)); else setInstallHelp(value => !value) }}>Add shop app</button>{customer?.profile && <button className="text-button" onClick={() => { setConsent(false); setPending({ pid: '', kind: 'profile', key: crypto.randomUUID() }) }}>My details</button>}{user && <button className="text-button" onClick={() => void logout(base)}>Sign out</button>}</div></header>
    {installHelp && <aside className="install-help"><strong>Keep this shop on your home screen</strong><p>Android: open your browser menu and choose “Install app” or “Add to Home screen”. iPhone: open this page in Safari, tap Share, then “Add to Home Screen”. You can also keep browsing here.</p></aside>}
    {error && <div className="panel" role="alert"><p>{error}</p><button className="secondary-button" onClick={() => setReload(value => value + 1)}>Try again</button></div>}
    {!catalog && !error && <p role="status">Opening the shop...</p>}
    {catalog && <>
      <section className="storefront-intro"><p className="eyebrow">FIND YOUR NEXT FAVOURITE</p><h1>{selected ? selected.name : catalog.collection?.name || 'A closer look at our jewellery.'}</h1><p>Browse our collection. Save the pieces you love, or ask us to call you.</p></section>
      {message && <p className="shop-feedback" role="status">{message}</p>}
      {detailId ? selected ? <article className="product-detail"><img src={`${API_URL}/suite/public/${slug}/images/${selected.id}`} alt={selected.name} /><div><p>{selected.category}</p><h2>{selected.name}</h2><p>{selected.price === null ? 'Ask for price' : `₹${Number(selected.price).toLocaleString('en-IN')}`}</p><button disabled={busy} className="secondary-button" onClick={() => void act({ pid: selected.id, kind: 'save', key: crypto.randomUUID() })}>{customer?.favourites.includes(selected.id) ? 'Remove favourite' : 'Save favourite'}</button><button className="primary-button" disabled={busy || customer?.callbacks.some(c => c.product_id === selected.id && c.status !== 'Closed')} onClick={() => void act({ pid: selected.id, kind: 'callback', key: crypto.randomUUID() })}>{customer?.callbacks.some(c => c.product_id === selected.id && c.status !== 'Closed') ? 'Callback requested' : 'Ask for a callback'}</button><a href={base}>Back to all jewellery</a></div></article> : <p>This piece is not available. <a href={base}>See the full catalog</a></p> : <>
        <nav className="collection-links" aria-label="Collections"><a href={base}>All jewellery</a>{catalog.collections.map(c => <a key={c.id} href={base + 'collections/' + c.id}>{c.name}</a>)}</nav>
        <div className="catalog-filters"><label>Search jewellery<input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="For example: gold necklace" /></label><label>Category<select value={category} onChange={event => setCategory(event.target.value)}>{['All', ...new Set(catalog.products.map(p => p.category))].map(c => <option key={c}>{c}</option>)}</select></label><label className="consent-line"><input type="checkbox" checked={savedOnly} onChange={event => setSavedOnly(event.target.checked)} /><span>My favourites</span></label></div>
        {savedOnly && !user?.phoneNumber && <p>Save a piece to create your favourites with a verified phone number.</p>}
        <div className="store-product-grid">{items.map(item => <article key={item.id}><a href={base + 'items/' + item.id}><img src={`${API_URL}/suite/public/${slug}/images/${item.id}`} alt={item.name} loading="lazy" /><h2>{item.name}</h2></a><p>{item.category} · {item.price === null ? 'Ask for price' : `₹${Number(item.price).toLocaleString('en-IN')}`}</p><div className="suite-actions"><button className="secondary-button" disabled={busy} onClick={() => void act({ pid: item.id, kind: 'save', key: crypto.randomUUID() })}>{customer?.favourites.includes(item.id) ? 'Saved · Remove' : 'Save favourite'}</button><a className="hero-link" href={base + 'items/' + item.id}>View & enquire</a></div></article>)}</div>
        {items.length === 0 && <p>No jewellery to show here yet. Try another category or come back soon.</p>}
      </>}
      <dialog className="profile-dialog" ref={dialog} aria-labelledby="customer-signup-title" onClose={() => setPending(null)}><div className="profile-dialog-heading"><h2 id="customer-signup-title">Keep in touch with {catalog.shop.name}</h2><button className="text-button" onClick={() => setPending(null)}>Cancel</button></div><p>Verify your phone to {pending?.kind === 'callback' ? 'request a callback about this piece' : pending?.kind === 'profile' ? 'update your contact choices' : 'save your favourite pieces'}. Browsing is always open.</p><PhoneVerification />{user?.phoneNumber && <div className="suite-form"><label>Your name<input value={name} maxLength={80} onChange={event => setName(event.target.value)} /></label><label className="consent-line"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} /><span>I agree to share my name and verified number with {catalog.shop.name} and Jewel Studio to manage my saved pieces and enquiries. The shop will call only when I request it.</span></label><label className="consent-line"><input type="checkbox" checked={marketing} onChange={event => setMarketing(event.target.checked)} /><span>Optional: this shop may contact me with offers and new collections.</span></label><button className="primary-button" disabled={busy || !consent || !name.trim()} onClick={() => void finishSignup()}>{busy ? 'Saving...' : pending?.kind === 'callback' ? 'Confirm callback request' : pending?.kind === 'profile' ? 'Save my details' : 'Save favourite'}</button></div>}{message && <p role="status">{message}</p>}</dialog>
    </>}
    <footer className="shop-footer"><span>Powered by Jewel Studio</span><a href="/privacy">Privacy & your details</a></footer>
  </main>
}
