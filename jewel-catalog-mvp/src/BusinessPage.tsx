import { lazy, Suspense, useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { hasPremium, needsSubscription, useAuth, type Shop, type ShopDetails } from './AuthContext'
import { SiteHeader, SiteFooter } from './SiteChrome'
import { StudioVerification } from './StudioVerification'
import { suiteRequest, type Product, type Collection, type Customer, type Callback } from './suiteApi'
import { apiFetch } from './api'
import { ShopGoldRates } from './ShopFrontSettings'
import { ShopBrandImage, shopPhotoPath, useOwnerShopPhoto } from './ShopPhoto'
import { shopPreviewUrl } from './shopLinks'
import { CatalogBoard, type FinishedImage } from './CatalogBoard'
import { AccountAccessNotice } from './AccountAccessNotice'
import { localTestGuest, localTestSample, sharedDemoMode } from './firebase'
import { PremiumSubscribe } from './PremiumSubscribe'
import { formatPhone, PhoneNumberInput } from './PhoneNumberInput'
import { ShopJourney } from './ShopJourney'
import { journeyStep } from './premiumJourney'
import { hasSupportContact, SupportLinks } from './Support'

const OwnerShopPreview = lazy(() => import('./Storefront').then(module => ({ default: module.OwnerShopPreview })))

export function BusinessNav() {
  const { account } = useAuth()
  const [open, setOpen] = useState(false)
  const menu = useRef<HTMLElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const path = window.location.pathname.replace(/\/+$/, '')
  useEffect(() => {
    if (!open) return
    function closeOutside(event: PointerEvent) {
      if (event.target instanceof Node && !menu.current?.contains(event.target)) setOpen(false)
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      setOpen(false)
      toggle.current?.focus()
    }
    document.addEventListener('pointerdown', closeOutside)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [open])
  const links = [['/business', 'My shop'], ['/business/catalog', 'Photos'], ['/business/details', 'Shop details'], ['/business/customers', 'Customers'],
    ...(account?.premium_mode === 'mock' ? [['/business/subscribe', 'Premium plan']] : []), ...(account?.admin ? [['/admin/leads', 'Platform leads']] : [])]
  const currentLabel = links.find(([href]) => href === path)?.[1] || 'My shop'
  return <nav ref={menu} className="business-nav" aria-label="Shop management">
    <button ref={toggle} type="button" className="business-nav-toggle" aria-expanded={open} aria-controls="business-nav-links" onClick={() => setOpen(value => !value)}>
      <span aria-hidden="true">☰</span> Shop menu <span className="business-nav-current">· {currentLabel}</span>
    </button>
    <div id="business-nav-links" className={`business-nav-links${open ? ' is-open' : ''}`}>
      {links.map(([href, label]) => <a key={href} href={href} aria-current={href === path ? 'page' : undefined} onClick={() => setOpen(false)}>{label}</a>)}
    </div>
  </nav>
}

type OwnerCatalog = { shop: Shop; products: Product[]; collections: Collection[] }

const shopColours = ['#43563e', '#685041', '#665278', '#355a68', '#853e49', '#665323']

function assignedShopColour(uid: string) {
  let index = 0
  for (const char of uid) index = (index * 31 + char.charCodeAt(0)) >>> 0
  return shopColours[index % shopColours.length]
}

function ShopDetailsForm({ shop }: { shop?: Shop }) {
  const { user, refreshAccount } = useAuth()
  const [name, setName] = useState(shop?.name || '')
  const [details, setDetails] = useState<ShopDetails>({
    description: shop?.details?.description || '', address: shop?.details?.address || '',
    opening_hours: shop?.details?.opening_hours || '', contact_phone: shop?.details?.contact_phone || '',
  })
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [field, setField] = useState<'name' | 'phone' | 'consent'>()
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [createdShopId, setCreatedShopId] = useState<string>()
  const [photoChange, setPhotoChange] = useState<File | null>()
  const [photoPreview, setPhotoPreview] = useState<string>()
  const [photoError, setPhotoError] = useState('')
  const [photoRevision, setPhotoRevision] = useState(0)
  const savedPhoto = useOwnerShopPhoto(shop?.id, photoRevision)
  const nameInput = useRef<HTMLInputElement>(null)
  const phoneInput = useRef<HTMLInputElement>(null)
  const consentInput = useRef<HTMLInputElement>(null)
  const [showOptional, setShowOptional] = useState(Boolean(shop))
  const colour = shop?.colour || assignedShopColour(user?.uid || '')
  const previewName = name.trim() || 'Your shop name'
  const needsConsent = !shop && !createdShopId && !localTestGuest
  const visiblePhoto = photoChange === undefined ? savedPhoto?.url : photoPreview

  useEffect(() => {
    if (!photoChange) {
      setPhotoPreview(undefined)
      return
    }
    const url = URL.createObjectURL(photoChange)
    setPhotoPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [photoChange])

  function choosePhoto(file?: File) {
    if (!file) return
    setNotice('')
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setPhotoError('Choose a JPG or PNG shop photo.')
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      setPhotoError('Shop photos must be 10 MB or smaller.')
      return
    }
    setPhotoError('')
    setPhotoChange(file)
  }

  async function save() {
    if (busy) return
    setError('')
    setField(undefined)
    setNotice('')
    if (name.trim().length < 2) {
      setField('name')
      setError('Enter a shop name with at least 2 characters.')
      nameInput.current?.focus()
      return
    }
    if (details.contact_phone && !/^\+[1-9][0-9]{7,14}$/.test(details.contact_phone)) {
      setField('phone')
      setError('Check the number. Choose the country code, then enter the mobile number, for example 98765 43210.')
      setShowOptional(true)
      requestAnimationFrame(() => phoneInput.current?.focus())
      return
    }
    if (needsConsent && !consent) {
      setField('consent')
      setError('Tick the box to agree, so we can create your shop.')
      consentInput.current?.focus()
      return
    }

    setBusy(true)
    let shopId = shop?.id || createdShopId
    try {
      const saved = shopId
        ? await suiteRequest<Shop>('/owner/shop', { name, details }, 'PATCH')
        : await suiteRequest<Shop>('/owner/shop', { name, colour, details, published: false, lead_consent: consent }, 'PUT')
      shopId = saved.id
      if (!shop) setCreatedShopId(shopId)
      if (photoChange !== undefined) {
        const body = photoChange ? new FormData() : undefined
        if (photoChange) body?.append('image', photoChange)
        const response = await apiFetch(shopPhotoPath(shopId), { method: body ? 'PUT' : 'DELETE', body })
        if (!response.ok) {
          const data = await response.json().catch(() => null)
          throw new Error(typeof data?.detail === 'string' ? data.detail : 'The photo could not be saved. Try again.')
        }
        setPhotoChange(undefined)
        setPhotoRevision(revision => revision + 1)
      }
      if (shop) {
        setName(saved.name)
        await refreshAccount()
        setNotice('Shop details saved.')
      } else {
        window.location.assign('/business/catalog')
      }
    } catch (reason) {
      setError(!shop && shopId ? `Your shop is saved. ${(reason as Error).message}` : (reason as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const fields = <div className="shop-detail-fields">
    <label>Description <span>(optional)</span>
      <textarea maxLength={500} rows={3} value={details.description} onChange={event => setDetails({ ...details, description: event.target.value })} />
    </label>
    <label>Address <span>(optional)</span>
      <textarea maxLength={300} rows={2} value={details.address} onChange={event => setDetails({ ...details, address: event.target.value })} />
    </label>
    <label>Opening hours <span>(optional)</span>
      <input maxLength={160} value={details.opening_hours} onChange={event => setDetails({ ...details, opening_hours: event.target.value })} />
    </label>
    <PhoneNumberInput label="Phone number for customers (optional)" inputRef={phoneInput} value={details.contact_phone}
      onChange={value => setDetails({ ...details, contact_phone: value })} invalid={field === 'phone'}
      describedBy={field === 'phone' ? 'shop-phone-help shop-phone-error' : 'shop-phone-help'} />
    <p id="shop-phone-help" className="field-help">Customers can call or WhatsApp you on this number.</p>
    {field === 'phone' && <p id="shop-phone-error" role="alert" className="error-message">{error}</p>}
  </div>

  return <form className="shop-details-form suite-form" noValidate onSubmit={event => { event.preventDefault(); void save() }}>
    <fieldset disabled={busy} className="shop-details-fields">
      <legend className="sr-only">Shop details</legend>
      <div className="shop-name-field">
        <label>Shop name
          <input ref={nameInput} required maxLength={80} value={name} placeholder="e.g. Meera Jewels"
            onChange={event => setName(event.target.value)} aria-invalid={field === 'name' || undefined}
            aria-describedby={field === 'name' ? 'shop-name-error' : undefined} />
        </label>
        {field === 'name' && <p id="shop-name-error" role="alert" className="error-message">{error}</p>}
      </div>
      <div className="shop-photo-field">
        <label htmlFor="shop-photo-input">Shop photo <span>(optional)</span></label>
        <p id="shop-photo-help" className="field-help">Use your logo or a photo of your shop. It shows next to your shop name. JPG or PNG, up to 10 MB.</p>
        <input id="shop-photo-input" type="file" accept="image/jpeg,image/png,image/webp" aria-describedby="shop-photo-help"
          onChange={event => { choosePhoto(event.currentTarget.files?.[0]); event.currentTarget.value = '' }} />
        {photoChange && <p className="field-help">Selected: {photoChange.name}</p>}
        <div className="shop-photo-actions">
          {(photoChange || (photoChange === null && savedPhoto?.url)) && <button type="button" className="text-button" onClick={() => { setPhotoChange(undefined); setPhotoError('') }}>Undo photo change</button>}
          {savedPhoto?.url && photoChange !== null && <button type="button" className="text-button" onClick={() => { setPhotoChange(null); setPhotoError('') }}>Remove photo</button>}
          {savedPhoto?.failed && <button type="button" className="text-button" onClick={() => setPhotoRevision(revision => revision + 1)}>Reload saved photo</button>}
        </div>
        {photoError && <p className="error-message" role="alert">{photoError}</p>}
      </div>
      <aside className="shop-details-preview" aria-label="How your shop name will look" style={{ '--shop-colour': colour } as CSSProperties}>
        <p>How your shop name will look</p>
        <div className="shop-brand"><ShopBrandImage key={visiblePhoto} name={previewName} src={visiblePhoto} />{previewName}</div>
      </aside>
      <div className="shop-details-options">
        {shop ? fields : <details open={showOptional} onToggle={event => setShowOptional(event.currentTarget.open)}>
          <summary>Add optional details</summary>
          <p className="field-help">Customers will see these details once your shop is live.</p>
          {fields}
        </details>}
      </div>
      <div className="shop-details-actions">
        {needsConsent && <>
          <label className="consent-line">
            <input ref={consentInput} type="checkbox" required checked={consent} onChange={event => setConsent(event.target.checked)}
              aria-invalid={field === 'consent' || undefined} aria-describedby={field === 'consent' ? 'shop-consent-error' : undefined} />
            <span>I agree that Jewel Studio can store my verified email, phone, and shop details to manage my shop.</span>
          </label>
          {field === 'consent' && <p id="shop-consent-error" role="alert" className="error-message">{error}</p>}
        </>}
        <button className="primary-button">{busy ? 'Saving...' : shop ? 'Save changes' : 'Save and add photos'}</button>
        {error && !field && <p role="alert" className="error-message">{error}</p>}
        {notice && <p role="status">{notice}</p>}
      </div>
    </fieldset>
  </form>
}

function canEditShop(user: ReturnType<typeof useAuth>['user']) {
  return sharedDemoMode || localTestGuest || Boolean(user?.emailVerified && user.phoneNumber)
}

function ShopDetailsPage({ shop }: { shop: Shop }) {
  const { user, account, refreshAccount } = useAuth()
  const [ratesOpen] = useState(() => window.location.hash === '#gold-rates')
  return <section className="shop-details-page">
    <ShopJourney account={account} current={journeyStep.details} />
    <div className="shop-details-heading">
      <div><h1>Shop details</h1><p>Change what customers see at the top of your shop page.</p></div>
      <a className="secondary-button" href={shopPreviewUrl()}>Check my shop</a>
    </div>
    {canEditShop(user) ? <>
      <ShopDetailsForm key={shop.id} shop={shop} />
      <details className="shop-rates" id="gold-rates" open={ratesOpen || undefined}><summary>Today&apos;s gold rates</summary>
        <ShopGoldRates key={shop.id} shop={shop} onSaved={refreshAccount} />
      </details>
    </> : <StudioVerification forShop />}
    <a className="hero-link" href="/business">Back to My shop</a>
  </section>
}

export function ShopSetup() {
  const { user, account, refreshAccount } = useAuth()
  const shop = account?.shop
  const premium = hasPremium(account)
  const [catalog, setCatalog] = useState<OwnerCatalog | null>(null)
  const [reload, setReload] = useState(0)
  const [catalogError, setCatalogError] = useState('')
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const shopId = shop?.id
  useEffect(() => {
    if (!shopId) return
    const controller = new AbortController()
    setCatalogError('')
    void suiteRequest<OwnerCatalog>('/owner/catalog', undefined, 'GET', controller.signal)
      .then(value => { if (!controller.signal.aborted) setCatalog(value) })
      .catch(error => { if (!controller.signal.aborted) setCatalogError(error.message) })
    return () => controller.abort()
  }, [shopId, reload])
  const productCount = catalog?.products.length || 0
  const visibleProducts = catalog?.products.filter(product => product.published) || []
  async function setPublished(published: boolean) {
    if (!shop || busy) return
    setBusy(true)
    setMessage('')
    try {
      await suiteRequest('/owner/shop', { published }, 'PATCH')
      setConfirm(false)
      await refreshAccount()
    } catch (error) {
      setMessage((error as Error).message)
    } finally {
      setBusy(false)
    }
  }
  if (!shop) return <section className="shop-details-page shop-setup">
    <ShopJourney account={account} current={journeyStep.details} />
    <p className="eyebrow">Step 2 of 6</p>
    <h1>Add your shop details</h1>
    <p>Start with your shop name. You can add a logo and other details now or later. Customers can&apos;t see anything until you make your shop live.</p>
    {canEditShop(user) ? <ShopDetailsForm /> : <StudioVerification forShop />}
  </section>

  const expired = !premium && Boolean(account?.premium_expires_at)
  const canBuy = account?.premium_mode === 'mock'
  const live = premium && shop.published
  const preview = <a className="secondary-button" href={shopPreviewUrl()}>Check my shop</a>
  let current: number = journeyStep.photos
  let next: { title: string; text: string; actions: ReactNode }
  if (!catalog) next = { title: 'Loading your shop', text: '', actions: null }
  else if (!productCount) next = {
    title: 'Add your first photo',
    text: 'Pick a photo you finished in Image Studio and give it a name and price. Adding a finished photo to your shop is free.',
    actions: <a className="primary-button" href="/business/catalog">Add photos</a>,
  }
  else if (localTestGuest) { current = journeyStep.check; next = {
    title: 'Check your test shop',
    text: 'This is a test shop, so it can\'t go live. You can still add photos and see how your shop looks.',
    actions: preview,
  } }
  else if (!premium) { current = journeyStep.premium; next = {
    title: expired ? 'Your Premium plan has ended' : 'Start Premium to open your shop',
    text: expired
      ? 'Your shop is hidden from customers, but your photos and details are saved. Renew Premium and your shop opens again on the same link.'
      : canBuy ? 'Your shop is ready to fill. Start Premium so customers can see it.' : 'Premium is not open to everyone yet. Contact us and we\'ll turn it on for your shop.',
    actions: <>{canBuy ? <a className="primary-button" href="/business/subscribe">{expired ? 'Renew Premium' : 'Start Premium'}</a> : hasSupportContact && <SupportLinks />}{preview}</>,
  } }
  else if (!visibleProducts.length) next = {
    title: 'Choose which photos customers can see',
    text: 'Your photos are saved but hidden. Open a photo in Photos, tick "Show on my shop page" and save.',
    actions: <a className="primary-button" href="/business/catalog">Choose photos</a>,
  }
  else if (!live) { current = journeyStep.check; next = {
    title: 'Check your shop, then make it live',
    text: 'Open your shop page to see what customers will see. When you\'re happy, make it live.',
    actions: <>{preview}{!confirm && <button type="button" className="primary-button" onClick={() => setConfirm(true)}>Make my shop live</button>}</>,
  } }
  else { current = journeyStep.share; next = {
    title: 'Your shop is live',
    text: 'Customers can now open your shop. Share your link so they find it.',
    actions: preview,
  } }

  return <section className="shop-setup">
    <ShopJourney account={account} current={current} productCount={catalog ? productCount : undefined} />
    <h1>{shop.name}</h1>
    {premium && <p className="shop-plan-line">Your Premium plan runs until {new Date(account!.premium_expires_at! * 1000).toLocaleDateString()}.</p>}
    <section className="panel premium-next" aria-labelledby="premium-next-title">
      <p className="eyebrow">What to do now</p>
      <h2 id="premium-next-title">{next.title}</h2>
      {next.text && <p>{next.text}</p>}
      {catalogError && <p role="alert">{catalogError} <button type="button" className="text-button" onClick={() => setReload(value => value + 1)}>Try again</button></p>}
      {!catalog && !catalogError && <p role="status">Checking your photos...</p>}
      {next.actions && <div className="suite-actions">{next.actions}</div>}
      {confirm && <div className="premium-publish-review">
        <h3>Customers will see {visibleProducts.length === 1 ? 'this photo' : `these ${visibleProducts.length} photos`}</h3>
        <ul>{visibleProducts.map(product => <li key={product.id}>{product.name}</li>)}</ul>
        <div className="suite-actions">
          <button type="button" className="primary-button" disabled={busy} onClick={() => void setPublished(true)}>{busy ? 'Opening your shop...' : 'Yes, make it live'}</button>
          <button type="button" className="text-button" disabled={busy} onClick={() => setConfirm(false)}>Not yet</button>
        </div>
      </div>}
      {message && <p className="error-message" role="alert">{message}</p>}
      {live && <ShopShare shop={shop} />}
    </section>
    <section className="shop-more" aria-labelledby="shop-more-title">
      <h2 id="shop-more-title">Other things you can do</h2>
      <ul>
        <li><a href="/business/catalog">Add, edit or reorder photos</a></li>
        <li><a href="/business/details">Change shop name, logo or contact details</a></li>
        <li><a href="/business/details#gold-rates">Set today&apos;s gold rates</a></li>
        <li><a href="/business/customers">See customers who asked you to call back</a></li>
        {live && <li><button type="button" className="text-button" disabled={busy} onClick={() => void setPublished(false)}>Hide my shop from customers</button></li>}
      </ul>
    </section>
  </section>
}

function ShopShare({ shop, collection, collectionPublished }: { shop: Shop; collection?: string; collectionPublished?: boolean }) {
  const [message, setMessage] = useState('')
  const [share, setShare] = useState<{ url: string; can_share: boolean; reason: string } | null>(null)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const query = collection ? '?collection=' + encodeURIComponent(collection) : ''
  const previewUrl = collection ? `/business/preview?collection=${encodeURIComponent(collection)}` : shopPreviewUrl()
  useEffect(() => {
    const controller = new AbortController()
    setShare(null); setError(''); setMessage('')
    void apiFetch('/suite/owner/share-link' + query, { signal: controller.signal }).then(async response => {
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Sharing details could not be loaded.')
      if (!controller.signal.aborted) setShare(data)
    }).catch(err => { if (!controller.signal.aborted) setError((err as Error).message) })
    return () => controller.abort()
  }, [shop.id, shop.published, collectionPublished, query, reload])
  async function qr() {
    try {
      const response = await apiFetch('/suite/owner/qr' + query)
      if (!response.ok) {
        const data = await response.json().catch(() => null)
        throw new Error(typeof data?.detail === 'string' ? data.detail : 'QR code could not be downloaded. Please try again.')
      }
      const object = URL.createObjectURL(await response.blob())
      const a = document.createElement('a'); a.href = object; a.download = 'shop-qr.png'; a.click()
      setTimeout(() => URL.revokeObjectURL(object), 1000)
    } catch (err) { setMessage((err as Error).message) }
  }
  return <div className="shop-share" id={collection ? undefined : 'share'}>
    <h3>{share?.can_share ? collection ? 'Share this group' : 'Share your shop' : 'Your shop link'}</h3>
    {share ? share.can_share ? <a href={share.url}>{share.url}</a> : <div className="tracking-notice" role="status"><p>{share.reason}</p><a href={previewUrl}>Check how it looks</a></div>
      : !error && <p role="status">Getting your shop link...</p>}
    {error && <p className="error-message" role="alert">{error}</p>}
    <div className="suite-actions"><button className="secondary-button" type="button" disabled={!share?.can_share} onClick={() => { if (share?.can_share) void navigator.clipboard.writeText(share.url).then(() => setMessage('Link copied.')).catch(() => setMessage('Select and copy the link above.')) }}>Copy link</button><button className="secondary-button" type="button" disabled={!share?.can_share} onClick={() => void qr()}>Download QR code</button><button className="text-button" type="button" onClick={() => setReload(value => value + 1)}>Refresh</button></div>
    {message && <p role="status">{message}</p>}
    {share?.can_share && !collection && <p className="field-help">Tip: send the link in your WhatsApp groups and status, add it to your Instagram bio, or print the QR code for your counter.</p>}
  </div>
}

function CatalogManager() {
  const { account } = useAuth()
  const premium = hasPremium(account)
  const [data, setData] = useState<OwnerCatalog | null>(null)
  const [jobs, setJobs] = useState<FinishedImage[]>([])
  const [message, setMessage] = useState('')
  const operation = useRef(false)
  const productForm = useRef<HTMLFormElement>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState({ id: '', job_id: '', name: '', category: 'Necklaces', price: '', published: premium })
  const [group, setGroup] = useState({ key: crypto.randomUUID() as string, name: '', product_ids: [] as string[], published: false })
  async function load() {
    try {
      if (localTestSample) await suiteRequest<void>('/owner/test-sample', undefined, 'POST')
      const [catalog, response] = await Promise.all([suiteRequest<OwnerCatalog>('/owner/catalog'), apiFetch('/jobs?limit=100')])
      if (!response.ok) throw new Error('Your finished images could not be loaded.')
      setData(catalog); setJobs((await response.json()).filter((j: { status: string }) => j.status === 'completed')); setError('')
    } catch (err) { setError((err as Error).message) }
  }
  useEffect(() => { void load() }, [])
  const catalogLoaded = Boolean(data)
  useEffect(() => {
    if (!catalogLoaded || window.location.hash !== '#catalog-board') return
    const frame = requestAnimationFrame(() => document.getElementById('catalog-board')?.scrollIntoView({ block: 'start' }))
    return () => cancelAnimationFrame(frame)
  }, [catalogLoaded])
  function beginOperation() {
    if (operation.current || !data) return false
    operation.current = true; setBusy(true); setError(''); setMessage('')
    return true
  }
  function endOperation() { operation.current = false; setBusy(false) }
  function focusProductForm() {
    requestAnimationFrame(() => {
      productForm.current?.scrollIntoView({ block: 'center', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })
      productForm.current?.querySelector<HTMLInputElement>('input[name=product-name]')?.focus({ preventScroll: true })
    })
  }
  function chooseImage(job: FinishedImage) {
    if (operation.current) return
    setError(''); setMessage('')
    const existing = data?.products.find(product => product.job_id === job.job_id)
    setDraft(existing ? { ...existing, price: existing.price || '' } : { id: '', job_id: job.job_id, name: job.filename.replace(/\.[^/.]+$/, '').slice(0, 100), category: 'Necklaces', price: '', published: premium })
    focusProductForm()
  }
  async function reorder(ids: string[]) {
    if (!data || !beginOperation()) return
    const before = data.products
    const byId = new Map(before.map(product => [product.id, product]))
    setData(current => current ? { ...current, products: ids.map(id => byId.get(id)!) } : current)
    try {
      await suiteRequest('/owner/catalog/order', { product_ids: ids }, 'PUT')
      setMessage('New order saved. Your shop page shows photos in this order.')
    } catch (err) {
      setData(current => current ? { ...current, products: before } : current)
      setError((err as Error).message)
    } finally { endOperation() }
  }
  async function remove(product: Product) {
    if (!beginOperation()) return false
    try {
      await suiteRequest('/owner/products/' + product.id, undefined, 'DELETE')
      setData(current => current ? { ...current, products: current.products.filter(item => item.id !== product.id), collections: current.collections.map(collection => ({ ...collection, product_ids: collection.product_ids.filter(id => id !== product.id) })) } : current)
      setGroup(current => ({ ...current, product_ids: current.product_ids.filter(id => id !== product.id) }))
      if (draft.id === product.id) setDraft({ id: '', job_id: '', name: '', category: 'Necklaces', price: '', published: premium })
      setMessage('Photo removed from your shop. The original stays in Image Studio.')
      return true
    } catch (err) { setError((err as Error).message); return false } finally { endOperation() }
  }
  async function saveProduct() {
    if (!beginOperation()) return
    try {
      const { id, ...body } = draft
      await suiteRequest(id ? '/owner/products/' + id : '/owner/products', { ...body, price: body.price || null }, id ? 'PATCH' : 'POST')
      setDraft({ id: '', job_id: '', name: '', category: 'Necklaces', price: '', published: premium }); await load(); setMessage('Photo saved to your shop.')
    } catch (err) { setError((err as Error).message) } finally { endOperation() }
  }
  async function saveGroup() {
    if (!beginOperation()) return
    try { await suiteRequest('/owner/collections/' + group.key, { name: group.name, product_ids: group.product_ids, published: group.published }, 'PUT'); setGroup({ key: crypto.randomUUID(), name: '', product_ids: [], published: false }); await load() }
    catch (err) { setError((err as Error).message) } finally { endOperation() }
  }
  const productCount = data?.products.length || 0
  return <section className="premium-catalog"><ShopJourney account={account} current={journeyStep.photos} productCount={data ? productCount : undefined} /><h1>Add your photos</h1>
    <p>{jobs.length || productCount ? 'Tap Add to catalog on a finished photo, give it a name and price, then save. Add as many as you like.' : 'You have no finished photos yet. Create one in Image Studio, then come back here. You can also tap Add to catalog on any finished photo in Image Studio.'}</p>
    <div className="suite-actions catalog-workspace-links">
      {jobs.length === 0 && <a className={productCount ? 'hero-link' : 'primary-button'} href="/studio">Create a photo in Image Studio</a>}
      {productCount > 0 && <a className="primary-button" href="/business">Next: check your shop <span aria-hidden="true">→</span></a>}
      {productCount > 0 && <a className="secondary-button" href={shopPreviewUrl()}>Check my shop</a>}
    </div>
    {error && <p role="alert" className="error-message">{error} <button className="text-button" onClick={() => void load()}>Reload</button></p>}
    {message && <p className="shop-feedback" role="status">{message}</p>}
    {!data && !error && <p role="status">Loading catalog...</p>}
    {data && <CatalogBoard products={data.products} jobs={jobs} busy={busy} onChoose={chooseImage} onReorder={reorder} onRemove={remove} onEdit={product => { if (!operation.current) { setDraft({ ...product, price: product.price || '' }); focusProductForm() } }} />}
    <form ref={productForm} className="panel suite-form" onSubmit={event => { event.preventDefault(); void saveProduct() }}><fieldset className="catalog-edit-fields" disabled={busy || !data}><h2>{draft.id ? 'Edit photo details' : 'Add a finished photo'}</h2><label>Photo<select value={draft.job_id} required disabled={!!draft.id} onChange={event => setDraft({ ...draft, job_id: event.target.value })}><option value="">Choose a photo</option>{jobs.map(job => <option key={job.job_id} value={job.job_id}>{job.filename} · {job.job_id.slice(0,8)}</option>)}{draft.id && !jobs.some(j => j.job_id === draft.job_id) && <option value={draft.job_id}>Saved photo</option>}</select></label>{jobs.length === 0 && <p className="field-help">No finished photos yet. <a href="/studio">Create one in Image Studio</a>. Test images can&apos;t be added.</p>}<label>Name of the piece<input name="product-name" required maxLength={100} value={draft.name} onChange={event => setDraft({ ...draft, name: event.target.value })} /></label><label>Type of jewellery<input required maxLength={40} list="jewellery-categories" value={draft.category} onChange={event => setDraft({ ...draft, category: event.target.value })} /><datalist id="jewellery-categories">{[...new Set(['Rings','Necklaces','Earrings','Bangles','Bracelets','Pendants','Sets', ...(data?.products.map(product => product.category) || [])])].map(c => <option key={c}>{c}</option>)}</datalist></label><label>Price in ₹ (optional)<input type="number" min="0" max="9999999999" step="0.01" value={draft.price} onChange={event => setDraft({ ...draft, price: event.target.value })} /></label><label className="consent-line"><input type="checkbox" checked={draft.published} disabled={!premium && !draft.published} onChange={event => setDraft({ ...draft, published: event.target.checked })} /><span>Show on my shop page</span></label>{!premium && <p className="field-help">You can save photos now. Start Premium to show them to customers.</p>}<button className="primary-button" disabled={busy}>{draft.id ? 'Save changes' : 'Add to my shop'}</button></fieldset></form>
    {productCount > 0 && <form className="panel suite-form" onSubmit={event => { event.preventDefault(); void saveGroup() }}><fieldset className="catalog-edit-fields" disabled={busy || !data}><h2>{data?.collections.some(c => c.key === group.key) ? 'Edit group' : 'Make a group'}</h2><p className="field-help">Groups let you share a few pieces together, for example Wedding picks. Each group gets its own link.</p><label>Group name<input required maxLength={80} placeholder="For example: Wedding picks" value={group.name} onChange={event => setGroup({ ...group, name: event.target.value })} /></label><fieldset><legend>Choose photos</legend>{data?.products.map(product => <label key={product.id} className="consent-line"><input type="checkbox" checked={group.product_ids.includes(product.id)} onChange={event => setGroup({ ...group, product_ids: event.target.checked ? [...group.product_ids, product.id] : group.product_ids.filter(id => id !== product.id) })} /><span>{product.name} {product.published ? '' : '(hidden from customers)'}</span></label>)}</fieldset><label className="consent-line"><input type="checkbox" checked={group.published} disabled={!premium && !group.published} onChange={event => setGroup({ ...group, published: event.target.checked })} /><span>Show this group to customers</span></label><button className="primary-button" disabled={busy}>Save group</button></fieldset></form>}
    {data?.collections.map(collection => <article className="panel" key={collection.id}><h3>{collection.name} · {collection.published ? 'Shown' : 'Hidden'}</h3><button className="text-button" onClick={() => setGroup({ key: collection.key, name: collection.name, product_ids: collection.product_ids, published: collection.published })}>Edit group</button><ShopShare shop={data.shop} collection={collection.id} collectionPublished={collection.published} /></article>)}
    {data && data.shop.published && premium && <ShopShare shop={data.shop} />}
  </section>
}

function CustomerManager({ admin = false }: { admin?: boolean }) {
  const [data, setData] = useState<{ customers: (Customer & { shop_name?: string })[]; callbacks?: Callback[]; owners?: { id: string; name: string; email: string; phone: string; shop_name: string }[] } | null>(null)
  const [error, setError] = useState('')
  async function load() { try { setData(await suiteRequest(admin ? '/admin/leads' : '/owner/customers')); setError('') } catch (err) { setError((err as Error).message) } }
  useEffect(() => { void load() }, [admin])
  return <section className="customer-manager"><h1>{admin ? 'Platform leads' : 'Your customers'}</h1><p>{admin ? 'Shop owners and customers across Jewel Studio.' : 'People who asked you to call back about a piece, and customers who signed up on your shop. Only send offers to people who said yes to offers.'}</p><button className="secondary-button" onClick={() => void load()}>Refresh</button>{error && <p role="alert" className="error-message">{error}</p>}{!data && !error && <p role="status">Loading contacts...</p>}
    {data?.owners && <div className="panel"><h2>Shop owners</h2>{data.owners.map(owner => <p key={owner.id}>{owner.shop_name} · {owner.email} · {formatPhone(owner.phone)}</p>)}</div>}
    <div className="panel"><h2>Customers who signed up</h2>{data?.customers.length === 0 && <p>No one has signed up yet. Share your shop link or QR code to get started.</p>}{data?.customers.map(customer => <p key={customer.id}>{customer.name} · <a href={'tel:' + customer.phone}>{formatPhone(customer.phone)}</a> · {customer.marketing ? 'Happy to get offers' : 'No offers, please'}</p>)}</div>
    {!admin && <div className="panel"><h2>Asked you to call back</h2>{data?.callbacks?.length === 0 && <p>No one has asked yet. When a customer taps Ask for a callback on a piece, they appear here.</p>}{data?.callbacks?.map(item => <article className="callback-card" key={item.id}><h3>{item.product_name}</h3><p>{item.name} · <a href={'tel:' + item.phone}>{formatPhone(item.phone)}</a> · {new Date(item.requested_at * 1000).toLocaleString()}</p><label>Status<select value={item.status} onChange={event => { void suiteRequest('/owner/callbacks/' + item.id, { status: event.target.value }, 'PATCH').then(load).catch(err => setError(err.message)) }}>{['New','Contacted','Closed'].map(status => <option key={status}>{status}</option>)}</select></label></article>)}</div>}
  </section>
}

export function BusinessPage() {
  const { account } = useAuth()
  const admin = window.location.pathname === '/admin/leads'
  const view = window.location.pathname.split('/')[2]
  if (view === 'preview' && account?.shop) return <Suspense fallback={<main className="app-shell"><p role="status">Opening your private shop preview...</p><SiteFooter /></main>}><OwnerShopPreview /></Suspense>
  return <main className="app-shell"><SiteHeader />{(account?.shop || admin) && <BusinessNav />}<div className="business-page">
    {!account ? <AccountAccessNotice />
      : admin ? <CustomerManager admin /> : view === 'subscribe' || (!account.shop && !localTestGuest && !sharedDemoMode && needsSubscription(account)) ? <PremiumSubscribe /> : !account.shop || !view ? <ShopSetup /> : view === 'catalog' ? <CatalogManager /> : view === 'details' ? <ShopDetailsPage shop={account.shop} /> : <CustomerManager />}
  </div><SiteFooter /></main>
}
