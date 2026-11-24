import { lazy, Suspense, useEffect, useState } from 'react'
import { useAuth, type Shop } from './AuthContext'
import { SiteHeader, SiteFooter } from './SiteChrome'
import { GoogleLink, PhoneVerification } from './PhoneVerification'
import { suiteRequest, type Product, type Collection, type Customer, type Callback } from './suiteApi'
import { apiFetch } from './api'
import { ShopFrontSettings } from './ShopFrontSettings'
import { shopPreviewUrl } from './shopLinks'

const OwnerShopPreview = lazy(() => import('./Storefront').then(module => ({ default: module.OwnerShopPreview })))

export function BusinessNav() {
  const { account } = useAuth()
  return <nav className="business-nav" aria-label="Shop management"><a href="/business">My shop</a><a href="/business/catalog">Catalog</a><a href="/business/customers">Customers</a>{account?.admin && <a href="/admin/leads">Platform leads</a>}</nav>
}

export function ShopSetup() {
  const { user, account, accountError, refreshAccount } = useAuth()
  const [name, setName] = useState(account?.shop?.name || '')
  const [colour, setColour] = useState(account?.shop?.colour || '#516343')
  const [published, setPublished] = useState(account?.shop?.published || false)
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const google = user?.providerData.some(provider => provider.providerId === 'google.com')
  const ready = google && user?.emailVerified && user?.phoneNumber
  async function save() {
    setBusy(true); setMessage('')
    try {
      await suiteRequest('/owner/shop', { name, colour, published, lead_consent: consent }, 'PUT')
      await refreshAccount(); setMessage('Shop saved. Your existing balance is kept; welcome credits are granted only once.')
    } catch (error) { setMessage((error as Error).message) } finally { setBusy(false) }
  }
  return <section className="shop-setup"><p className="eyebrow">YOUR SHOP, ONLINE</p><h1>{account?.shop ? 'My shop' : 'Set up your shop'}</h1><p>Link Google, verify your phone, and set up your shop. New shop owners receive 10 welcome credits; existing balances stay unchanged, with no second bonus. Your catalog and shop app are included during beta.</p>
    {accountError && <p className="error-message" role="alert">{accountError} <button className="text-button" onClick={() => void refreshAccount()}>Try again</button></p>}
    <div className="onboarding-grid"><div className="panel"><h2>1. Your account</h2><GoogleLink /><PhoneVerification /></div>
    <form className="panel suite-form" onSubmit={event => { event.preventDefault(); void save() }}><h2>2. Shop details</h2><label>Shop name<input required minLength={2} maxLength={80} value={name} onChange={event => setName(event.target.value)} /></label><label>Shop colour<input type="color" value={colour} onChange={event => setColour(event.target.value)} /></label><label className="consent-line"><input type="checkbox" checked={published} onChange={event => setPublished(event.target.checked)} /><span>Publish my shop so customers can open its link and QR code.</span></label><label className="consent-line"><input type="checkbox" required checked={consent} onChange={event => setConsent(event.target.checked)} /><span>I agree that Jewel Studio stores my verified phone, email and shop details to manage my shop account. This does not sign me up for promotional messages.</span></label><button className="primary-button" disabled={!ready || busy}>{busy ? 'Saving...' : 'Save shop'}</button>{!ready && <p className="field-help">Link Google and verify your phone before saving.</p>}{message && <p role="status">{message}</p>}</form></div>
    {account?.shop && <><ShopFrontSettings key={account.shop.id} shop={account.shop} onSaved={refreshAccount} /><ShopShare shop={account.shop} /></>}
  </section>
}

function ShopShare({ shop, collection, collectionPublished }: { shop: Shop; collection?: string; collectionPublished?: boolean }) {
  const [message, setMessage] = useState('')
  const [share, setShare] = useState<{ url: string; can_share: boolean; reason: string } | null>(null)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const query = collection ? '?collection=' + encodeURIComponent(collection) : ''
  const previewUrl = `/shop/${shop.slug}/${collection ? 'collections/' + collection : ''}`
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
  return <div className="shop-share">
    <p>{share?.can_share ? 'Share with customers' : 'Shop preview'}</p>
    {share ? share.can_share ? <a href={share.url}>{share.url}</a> : <div className="tracking-notice" role="status"><p>{share.reason}</p>{shop.published && <a href={previewUrl}>Open shop preview on this computer</a>}</div>
      : !error && <p role="status">Checking your shop link...</p>}
    {error && <p className="error-message" role="alert">{error}</p>}
    <div className="suite-actions"><button className="secondary-button" type="button" disabled={!share?.can_share} onClick={() => { if (share?.can_share) void navigator.clipboard.writeText(share.url).then(() => setMessage('Link copied.')).catch(() => setMessage('Select and copy the link above.')) }}>Copy link</button><button className="secondary-button" type="button" disabled={!share?.can_share} onClick={() => void qr()}>Download QR</button><button className="text-button" type="button" onClick={() => setReload(value => value + 1)}>Check sharing again</button></div>
    {message && <p role="status">{message}</p>}
  </div>
}

function OwnerPhoto({ id, name }: { id: string; name: string }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    let object = ''
    void apiFetch('/suite/owner/products/' + id + '/image', { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error()
      const blob = await response.blob()
      if (controller.signal.aborted) return
      object = URL.createObjectURL(blob); setUrl(object)
    }).catch(() => { /* Keep a useful fallback when a file is unavailable. */ })
    return () => { controller.abort(); if (object) URL.revokeObjectURL(object) }
  }, [id])
  return url ? <img className="owner-product-preview" src={url} alt={name} /> : <p>Image preview is loading or unavailable.</p>
}

function CatalogManager() {
  const [data, setData] = useState<{ shop: Shop; products: Product[]; collections: Collection[] } | null>(null)
  const [jobs, setJobs] = useState<{ job_id: string; filename: string; status: string }[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState({ id: '', job_id: '', name: '', category: 'Necklaces', price: '', published: false })
  const [group, setGroup] = useState({ key: crypto.randomUUID() as string, name: '', product_ids: [] as string[], published: false })
  async function load() {
    try {
      const [catalog, response] = await Promise.all([suiteRequest<typeof data>('/owner/catalog'), apiFetch('/jobs?limit=100')])
      if (!response.ok) throw new Error('Your generated images could not be loaded.')
      setData(catalog); setJobs((await response.json()).filter((j: { status: string }) => j.status === 'completed')); setError('')
    } catch (err) { setError((err as Error).message) }
  }
  useEffect(() => { void load() }, [])
  async function saveProduct() {
    setBusy(true); setError('')
    try {
      const { id, ...body } = draft
      await suiteRequest(id ? '/owner/products/' + id : '/owner/products', { ...body, price: body.price || null }, id ? 'PATCH' : 'POST')
      setDraft({ id: '', job_id: '', name: '', category: 'Necklaces', price: '', published: false }); await load()
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  async function saveGroup() {
    setBusy(true); setError('')
    try { await suiteRequest('/owner/collections/' + group.key, { name: group.name, product_ids: group.product_ids, published: group.published }, 'PUT'); setGroup({ key: crypto.randomUUID(), name: '', product_ids: [], published: false }); await load() }
    catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return <section><h1>Your catalog</h1><p>Add your finished images, organise them, and choose what customers can see. Published photos stay in your catalog even if you delete the original generation request.</p><div className="suite-actions catalog-workspace-links"><a className="hero-cta" href="/studio">Generate an image</a><a className="hero-link" href={shopPreviewUrl()} target="_blank" rel="noopener noreferrer">Preview my shop, including drafts ↗</a></div>
    {error && <p role="alert" className="error-message">{error} <button className="text-button" onClick={() => void load()}>Reload</button></p>}
    {!data && !error && <p role="status">Loading catalog...</p>}
    <form className="panel suite-form" onSubmit={event => { event.preventDefault(); void saveProduct() }}><h2>{draft.id ? 'Edit product' : 'Add a generated image'}</h2><label>Finished image<select value={draft.job_id} required disabled={!!draft.id} onChange={event => setDraft({ ...draft, job_id: event.target.value })}><option value="">Choose an image</option>{jobs.map(job => <option key={job.job_id} value={job.job_id}>{job.filename} · {job.job_id.slice(0,8)}</option>)}{draft.id && !jobs.some(j => j.job_id === draft.job_id) && <option value={draft.job_id}>Saved catalog image</option>}</select></label>{jobs.length === 0 && <p className="field-help">No finished images yet. <a href="/studio">Create an image</a>. Mock previews cannot be added.</p>}<label>Product name<input required maxLength={100} value={draft.name} onChange={event => setDraft({ ...draft, name: event.target.value })} /></label><label>Category<input required maxLength={40} list="jewellery-categories" value={draft.category} onChange={event => setDraft({ ...draft, category: event.target.value })} /><datalist id="jewellery-categories">{['Rings','Necklaces','Earrings','Bangles','Bracelets','Pendants','Sets'].map(c => <option key={c}>{c}</option>)}</datalist></label><label>Price in ₹ (optional)<input type="number" min="0" max="9999999999" step="0.01" value={draft.price} onChange={event => setDraft({ ...draft, price: event.target.value })} /></label><label className="consent-line"><input type="checkbox" checked={draft.published} onChange={event => setDraft({ ...draft, published: event.target.checked })} /><span>Show this product in my published shop</span></label><button className="primary-button" disabled={busy}>Save product</button></form>
    <h2>Preview your products</h2><div className="managed-products">{data?.products.map(product => <article className="panel" key={product.id}><OwnerPhoto id={product.id} name={product.name} /><h3>{product.name}</h3><p>{product.category} · {product.published ? 'Published' : 'Draft'}</p><p>{product.price === null ? 'Ask for price' : `₹${Number(product.price).toLocaleString('en-IN')}`}</p><button className="text-button" onClick={() => setDraft({ ...product, price: product.price || '' })}>Edit product</button><p><a className="hero-link" href={shopPreviewUrl(product.category, product.id)} target="_blank" rel="noopener noreferrer">Preview in my shop ↗</a></p></article>)}</div>
    <form className="panel suite-form" onSubmit={event => { event.preventDefault(); void saveGroup() }}><h2>{data?.collections.some(c => c.key === group.key) ? 'Edit collection' : 'Create a collection'}</h2><label>Collection name<input required maxLength={80} placeholder="For example: Wedding picks" value={group.name} onChange={event => setGroup({ ...group, name: event.target.value })} /></label><fieldset><legend>Choose products</legend>{data?.products.map(product => <label key={product.id} className="consent-line"><input type="checkbox" checked={group.product_ids.includes(product.id)} onChange={event => setGroup({ ...group, product_ids: event.target.checked ? [...group.product_ids, product.id] : group.product_ids.filter(id => id !== product.id) })} /><span>{product.name} {product.published ? '' : '(draft; hidden from customers)'}</span></label>)}</fieldset><label className="consent-line"><input type="checkbox" checked={group.published} onChange={event => setGroup({ ...group, published: event.target.checked })} /><span>Publish this collection</span></label><button className="primary-button" disabled={busy}>Save collection</button></form>
    {data?.collections.map(collection => <article className="panel" key={collection.id}><h3>{collection.name} · {collection.published ? 'Published' : 'Draft'}</h3><button className="text-button" onClick={() => setGroup({ key: collection.key, name: collection.name, product_ids: collection.product_ids, published: collection.published })}>Edit collection</button><ShopShare shop={data.shop} collection={collection.id} collectionPublished={collection.published} /></article>)}
    {data && <ShopShare shop={data.shop} />}
  </section>
}

function CustomerManager({ admin = false }: { admin?: boolean }) {
  const [data, setData] = useState<{ customers: (Customer & { shop_name?: string })[]; callbacks?: Callback[]; owners?: { id: string; name: string; email: string; phone: string; shop_name: string }[] } | null>(null)
  const [error, setError] = useState('')
  async function load() { try { setData(await suiteRequest(admin ? '/admin/leads' : '/owner/customers')); setError('') } catch (err) { setError((err as Error).message) } }
  useEffect(() => { void load() }, [admin])
  return <section><h1>{admin ? 'Platform leads' : 'Your customers'}</h1><p>Contact customers about their callback requests. Send promotions only when they have opted in.</p><button className="secondary-button" onClick={() => void load()}>Refresh</button>{error && <p role="alert" className="error-message">{error}</p>}{!data && !error && <p role="status">Loading contacts...</p>}
    {data?.owners && <div className="panel"><h2>Shop owners</h2>{data.owners.map(owner => <p key={owner.id}>{owner.shop_name} · {owner.email} · {owner.phone}</p>)}</div>}
    <div className="panel"><h2>Customer signups</h2>{data?.customers.length === 0 && <p>No customer signups yet. Share your shop QR to get started.</p>}{data?.customers.map(customer => <p key={customer.id}>{customer.name} · <a href={'tel:' + customer.phone}>{customer.phone}</a> · {customer.marketing ? 'Promotions allowed' : 'No promotions'}</p>)}</div>
    {!admin && <div className="panel"><h2>Callback requests</h2>{data?.callbacks?.length === 0 && <p>No callbacks requested yet.</p>}{data?.callbacks?.map(item => <article className="callback-card" key={item.id}><h3>{item.product_name}</h3><p>{item.name} · <a href={'tel:' + item.phone}>{item.phone}</a> · {new Date(item.requested_at * 1000).toLocaleString()}</p><label>Status<select value={item.status} onChange={event => { void suiteRequest('/owner/callbacks/' + item.id, { status: event.target.value }, 'PATCH').then(load).catch(err => setError(err.message)) }}>{['New','Contacted','Closed'].map(status => <option key={status}>{status}</option>)}</select></label></article>)}</div>}
  </section>
}

export function BusinessPage() {
  const { account, accountError, refreshAccount } = useAuth()
  const admin = window.location.pathname === '/admin/leads'
  const view = window.location.pathname.split('/')[2]
  if (view === 'preview' && account?.shop) return <Suspense fallback={<p role="status">Opening your private shop preview...</p>}><OwnerShopPreview /></Suspense>
  return <main className="app-shell"><SiteHeader /><BusinessNav /><div className="business-page">
    {!account ? <p role="status">{accountError || 'Loading your shop...'} {accountError && <button className="text-button" onClick={() => void refreshAccount()}>Try again</button>}</p>
      : admin ? <CustomerManager admin /> : !account.shop || !view ? <ShopSetup /> : view === 'catalog' ? <CatalogManager /> : <CustomerManager />}
  </div><SiteFooter /></main>
}
