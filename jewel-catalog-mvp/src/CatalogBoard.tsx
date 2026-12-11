import { type DragEvent, useEffect, useState } from 'react'
import { apiFetch } from './api'
import { type Product } from './suiteApi'
import { shopPreviewUrl } from './shopLinks'

export type FinishedImage = { job_id: string; filename: string; status: string }
const DRAG_TYPE = 'application/x-jewel-catalog'

function CatalogThumb({ path, name }: { path: string; name: string }) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    let objectUrl = ''
    setUrl(''); setFailed(false)
    void apiFetch(path, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Image unavailable')
      const blob = await response.blob()
      if (!controller.signal.aborted) { objectUrl = URL.createObjectURL(blob); setUrl(objectUrl) }
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [path])
  return url ? <img className="owner-product-preview" src={url} alt={name} draggable={false} /> : <div className="catalog-photo-placeholder" role="status">{failed ? 'Image unavailable. Reload the catalog to try again.' : 'Loading image...'}</div>
}

type Props = {
  products: Product[]; jobs: FinishedImage[]; busy: boolean
  onChoose: (job: FinishedImage) => void; onEdit: (product: Product) => void
  onReorder: (ids: string[]) => Promise<void>; onRemove: (product: Product) => Promise<boolean>
}

export function CatalogBoard({ products, jobs, busy, onChoose, onEdit, onReorder, onRemove }: Props) {
  const [dragging, setDragging] = useState('')
  const [over, setOver] = useState('')
  const [removing, setRemoving] = useState('')
  const [notice, setNotice] = useState('')
  const [visibleJobs, setVisibleJobs] = useState(12)
  const available = jobs.filter(job => !products.some(product => product.job_id === job.job_id))
  function start(event: DragEvent, kind: 'job' | 'product', id: string) {
    if (busy || (event.target as HTMLElement).closest('button, a, input')) { event.preventDefault(); return }
    event.dataTransfer.setData(DRAG_TYPE, JSON.stringify({ kind, id }))
    event.dataTransfer.effectAllowed = kind === 'job' ? 'copyMove' : 'move'
    setDragging(id); setNotice('')
  }
  function finish() { setDragging(''); setOver('') }
  function read(event: DragEvent): { kind: string; id: string } | null {
    try {
      const value: unknown = JSON.parse(event.dataTransfer.getData(DRAG_TYPE))
      if (value && typeof value === 'object' && 'kind' in value && 'id' in value && typeof value.kind === 'string' && typeof value.id === 'string') return { kind: value.kind, id: value.id }
    } catch { /* Ignore browser file/link drags; only account-owned choices are accepted. */ }
    return null
  }
  function move(id: string, to: number) {
    if (busy) return
    const ids = products.map(product => product.id)
    const from = ids.indexOf(id)
    if (from < 0 || to < 0 || to >= ids.length || from === to) return
    ids.splice(to, 0, ids.splice(from, 1)[0])
    void onReorder(ids)
  }
  function drop(event: DragEvent, target?: string) {
    event.preventDefault(); event.stopPropagation(); finish()
    if (busy) return
    const value = read(event)
    if (value?.kind === 'job') {
      const job = jobs.find(item => item.job_id === value.id)
      if (job) { onChoose(job); return }
    } else if (value?.kind === 'product' && target) {
      move(value.id, products.findIndex(item => item.id === target)); return
    }
    setNotice('Outside image uploads and image links are not accepted. Create your image in Jewel Studio first, then choose a finished image below.')
  }
  function hover(event: DragEvent, id: string) {
    if (!busy && (event.dataTransfer.types.includes(DRAG_TYPE) || event.dataTransfer.types.includes('Files'))) {
      event.preventDefault(); event.stopPropagation()
      event.dataTransfer.dropEffect = dragging.startsWith('job:') ? 'copy' : 'move'
      setOver(id)
    }
  }
  return <section id="catalog-board" className="catalog-board" aria-labelledby="catalog-board-heading" aria-busy={busy}>
    <div className="shop-section-heading"><div><p className="eyebrow">ARRANGE YOUR SHOP</p><h2 id="catalog-board-heading" tabIndex={-1}>Your catalog, your order.</h2></div><span className="shop-piece-count">{products.length} {products.length === 1 ? 'image' : 'images'}</span></div>
    <p className="field-help">Only your completed Jewel Studio images can be added. Outside image uploads and image links are not accepted. Adding a finished image to your catalog uses no extra credit.</p>
    <p id="catalog-drag-help" className="field-help">Drag products onto each other to rearrange them. Your order saves automatically and appears in your shop. On a phone or keyboard, use Move earlier and Move later.</p>
    <div className={`catalog-add-drop ${over === 'add' ? 'drag-over' : ''}`} onDragOver={event => hover(event, 'add')} onDragLeave={() => setOver('')} onDrop={event => drop(event)}>
      <span aria-hidden="true">＋</span><div><strong>Drop a finished image here to add it</strong><p>Or select Add to catalog below, then choose a name and category before saving.</p></div>
    </div>
    {notice && <p role="status" className="field-help">{notice}</p>}
    <div className="catalog-finished-tray" aria-label="Finished images ready to add">{available.slice(0, visibleJobs).map(job => <article key={job.job_id} className="catalog-finished-image" draggable={!busy} onDragStart={event => start(event, 'job', job.job_id)} onDragEnd={finish}>
      <CatalogThumb path={`/jobs/${job.job_id}/result`} name={job.filename} /><strong>{job.filename}</strong><button type="button" className="secondary-button" disabled={busy} onClick={() => onChoose(job)}>Add to catalog</button>
    </article>)}</div>
    {available.length > visibleJobs && <button type="button" className="text-button" onClick={() => setVisibleJobs(value => value + 12)}>Show more finished images</button>}
    {available.length === 0 && <p className="field-help">{jobs.length ? 'All available finished images are already in your catalog.' : 'Finished images will appear here. Mock previews cannot be added.'} <a href="/studio">Create an image</a></p>}
    <div className="managed-products catalog-sortable-grid">{products.map((product, index) => <article key={product.id} data-product-id={product.id} className={`panel catalog-sortable-card ${dragging === product.id ? 'is-dragging' : ''} ${over === product.id ? 'drag-over' : ''}`} draggable={!busy} aria-describedby="catalog-drag-help" onDragStart={event => start(event, 'product', product.id)} onDragEnd={finish} onDragOver={event => hover(event, product.id)} onDragLeave={() => setOver('')} onDrop={event => drop(event, product.id)}>
      <div className="catalog-card-position"><span>{String(index + 1).padStart(2, '0')}</span><span aria-hidden="true">⠿ Drag to arrange</span></div>
      <CatalogThumb path={`/suite/owner/products/${product.id}/image`} name={product.name} /><h3>{product.name}</h3><p>{product.category} · {product.published ? 'Published' : 'Draft'}</p><p>{product.price === null ? 'Ask for price' : `₹${Number(product.price).toLocaleString('en-IN')}`}</p>
      <div className="catalog-move-buttons"><button type="button" className="secondary-button" aria-label={`Move ${product.name} earlier`} disabled={busy || index === 0} onClick={() => move(product.id, index - 1)}>← Move earlier</button><button type="button" className="secondary-button" aria-label={`Move ${product.name} later`} disabled={busy || index === products.length - 1} onClick={() => move(product.id, index + 1)}>Move later →</button></div>
      <div className="suite-actions"><button type="button" className="text-button" disabled={busy} onClick={() => onEdit(product)}>Edit product</button><button type="button" className="text-button" disabled={busy} onClick={() => setRemoving(product.id)}>Remove</button></div>
      <p><a className="hero-link" href={shopPreviewUrl(product.category, product.id)} target="_blank" rel="noopener noreferrer">Preview in my shop ↗</a></p>
      {removing === product.id && <div className="catalog-remove-confirm" role="group" aria-label={`Remove ${product.name}`}><p>Remove this image from the catalog and its collections? Your original result and credit history stay in your account.</p><button type="button" className="secondary-button" disabled={busy} onClick={() => void onRemove(product).then(done => { if (done) { setRemoving(''); requestAnimationFrame(() => document.getElementById('catalog-board-heading')?.focus({ preventScroll: true })) } })}>Confirm removal</button><button type="button" className="text-button" disabled={busy} onClick={() => setRemoving('')}>Keep image</button></div>}
    </article>)}</div>
    {products.length === 0 && <p className="field-help">Your catalog is empty. Add a finished image to start your collection.</p>}
  </section>
}
