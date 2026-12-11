import { type ReactNode, useEffect, useRef, useState } from 'react'
import { hasPremium, useAuth, type Shop } from './AuthContext'
import { suiteRequest, type Product } from './suiteApi'
import { shopPreviewUrl } from './shopLinks'

export function AddToShop({ job, onClose, children }: { job: { id: string; filename: string }; onClose: () => void; children: ReactNode }) {
  const { account } = useAuth()
  const premium = hasPremium(account)
  const dialog = useRef<HTMLDialogElement>(null)
  const [shop, setShop] = useState<Shop | null>(account?.shop || null)
  const [product, setProduct] = useState<Product | null>(null)
  const [name, setName] = useState(job.filename.replace(/\.[^/.]+$/, ''))
  const [category, setCategory] = useState('')
  const [price, setPrice] = useState('')
  const [published, setPublished] = useState(false)
  const [categories, setCategories] = useState(['Rings', 'Necklaces', 'Earrings', 'Bangles', 'Bracelets', 'Pendants', 'Sets'])
  const [loading, setLoading] = useState(Boolean(account?.shop))
  const [catalogLoaded, setCatalogLoaded] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { element?.close(); document.body.style.overflow = previous }
  }, [])
  useEffect(() => {
    if (!account?.shop) return
    let active = true
    setLoading(true); setCatalogLoaded(false); setError('')
    void suiteRequest<{ shop: Shop; products: Product[] }>('/owner/catalog').then(data => {
      if (!active) return
      setShop(data.shop)
      setCategories(current => [...new Set([...current, ...data.products.map(item => item.category)])])
      const existing = data.products.find(item => item.job_id === job.id)
      if (existing) {
        setProduct(existing); setName(existing.name); setCategory(existing.category); setPrice(existing.price || ''); setPublished(existing.published)
      }
      setCatalogLoaded(true)
    }).catch(err => { if (active) setError(err.message) }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [job.id, account?.shop?.id, reload])
  async function save() {
    if (saving || loading || !catalogLoaded) return
    setSaving(true); setError('')
    try {
      const result = await suiteRequest<Product>(product ? '/owner/products/' + product.id : '/owner/products', {
        job_id: job.id, name: name.trim(), category: category.trim(), price: price || null, published,
      }, product ? 'PATCH' : 'POST')
      setProduct(result)
      setSaved(true)
    } catch (err) { setError((err as Error).message) } finally { setSaving(false) }
  }
  const appUrl = shop ? `/shop/${shop.slug}/?category=${encodeURIComponent(category.trim())}` : ''
  return <dialog ref={dialog} className="history-preview-dialog add-to-shop-dialog" aria-labelledby="add-to-shop-title" onClose={() => { if (!dialog.current?.open) onClose() }} onCancel={event => { if (saving) event.preventDefault() }}>
    <div className="profile-dialog-heading"><div><span className="eyebrow">FROM IMAGE TO CATALOG</span><h2 id="add-to-shop-title">{saved ? 'Image saved to your catalog' : 'Add to catalog'}</h2></div><button type="button" className="text-button" disabled={saving} onClick={() => dialog.current?.close()}>Close</button></div>
    <div className="add-to-shop-layout"><div className="add-to-shop-image">{children}</div><div>
      {!shop ? <><p>Set up your shop first. You can add your image later from Recent creations.</p><a className="hero-cta" href="/business">Set up my shop</a></>
        : saved ? <div role="status"><h3>{name}</h3><p>Category: <strong>{category}</strong></p><p>{published && premium ? shop.published ? 'Customers can now see this image in your shop app.' : 'The product is ready, but your shop is still unpublished.' : 'Saved as a draft. Customers cannot see it yet.'}</p><div className="suite-actions"><a className="hero-cta" href={shopPreviewUrl(category.trim(), product?.id)} target="_blank" rel="noopener noreferrer">Preview image in my shop ↗</a>{premium && published && shop.published && <a className="hero-link" href={appUrl} target="_blank" rel="noopener noreferrer">Open customer shop ↗</a>}<a className="hero-link" href="/business/catalog" target="_blank" rel="noopener noreferrer">Manage catalog ↗</a>{!shop.published && <a className="hero-link" href="/business" target="_blank" rel="noopener noreferrer">Publish my shop ↗</a>}</div></div>
          : <form className="suite-form" onSubmit={event => { event.preventDefault(); void save() }}><p>Choose where this image belongs. Adding it to your catalog does not use another credit.</p>{loading && <p role="status">Loading your categories...</p>}<label>Product name<input autoFocus required maxLength={100} value={name} disabled={loading || saving} onChange={event => setName(event.target.value)} /></label><label>Category<input list="publish-categories" placeholder="Choose or type a category" required maxLength={40} value={category} disabled={loading || saving} onChange={event => setCategory(event.target.value)} /><datalist id="publish-categories">{categories.map(item => <option key={item}>{item}</option>)}</datalist></label><label>Price in ₹ (optional)<input type="number" min="0" step="0.01" value={price} disabled={loading || saving} onChange={event => setPrice(event.target.value)} /></label><label className="consent-line"><input type="checkbox" checked={published} disabled={loading || saving || (!premium && !published)} onChange={event => setPublished(event.target.checked)} /><span>Show this image in my shop app</span></label>{!premium && <p className="field-help">Activate Premium Catalog to publish this product.</p>}{premium && !shop.published && <p className="field-help">Your shop is not published yet. You can save this product now, then publish the shop from My shop.</p>}{error && <p className="error-message" role="alert">{error} <button type="button" className="text-button" disabled={saving} onClick={() => setReload(value => value + 1)}>Reload categories</button></p>}<button type="submit" className="primary-button" disabled={loading || saving || !catalogLoaded || !category.trim() || !name.trim()}>{saving ? 'Saving...' : published ? 'Add to shop app' : 'Save as draft'}</button></form>}
    </div></div>
  </dialog>
}
