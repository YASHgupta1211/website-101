import {
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
  useEffect,
  lazy,
  Suspense,
  useRef,
  useState,
} from 'react'
import { SiteHeader, SiteFooter } from './SiteChrome'
import { useAuth } from './AuthContext'
import { AuthPage } from './AuthPage'
import { apiFetch } from './api'
import { WalletPage, PlansPage, PlansSection } from './WalletPage'
import { AddToShop } from './AddToShop'
import { shopPreviewUrl } from './shopLinks'
const BusinessPage = lazy(() => import('./BusinessPage').then(module => ({ default: module.BusinessPage })))
const Storefront = lazy(() => import('./Storefront').then(module => ({ default: module.Storefront })))
function BusinessView() { return <Suspense fallback={<p role="status">Opening your shop tools...</p>}><BusinessPage /></Suspense> }

type ModelType = 'Product only' | 'Female' | 'Male'
type Preferences = {
  model_type: ModelType
  background?: string
  use_case?: string
  age_range: string
  skin_tone: string
  outfit: string
  notes?: string
}
type JobStatus = 'received' | 'queued' | 'processing' | 'completed' | 'failed' | 'mock_completed'
type SavedJob = {
  id: string
  filename: string
  createdAt: number
  status: JobStatus
  preferences: Preferences
}
type ImageFile = { file: File; url: string }

const MAX_FILE_SIZE = 10 * 1024 * 1024
const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const BACKGROUNDS = [
  { key: 'ivory', label: 'Soft ivory' },
  { key: 'sand', label: 'Warm sand' },
  { key: 'midnight', label: 'Midnight' },
]
const STATUS_LABELS: Record<JobStatus, string> = {
  received: 'Queued', queued: 'Queued', processing: 'Generating',
  completed: 'Ready', failed: 'Generation failed', mock_completed: 'Preview mode complete',
}
const DEFAULT_PREFERENCES: Preferences = {
  model_type: 'Product only', use_case: 'Product catalog', age_range: '20-25',
  skin_tone: 'Choose for me', outfit: 'Traditional',
}

function PrivateImage({ path, alt, reload, onError }: {
  path: string; alt: string; reload: number; onError: () => void
}) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  const errorHandler = useRef(onError)
  errorHandler.current = onError
  useEffect(() => {
    const controller = new AbortController()
    let objectUrl = ''
    setUrl('')
    setFailed(false)
    void apiFetch(path, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Image unavailable')
      const blob = await response.blob()
      if (!blob.type.startsWith('image/')) throw new Error('Invalid image response')
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob)
      setUrl(objectUrl)
    }).catch(() => {
      if (!controller.signal.aborted) { setFailed(true); errorHandler.current() }
    })
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [path, reload])
  if (failed) return <span className="image-unavailable">Image unavailable</span>
  return url ? <img src={url} alt={alt} onError={() => { setFailed(true); errorHandler.current() }} /> : <span role="status">Loading photo...</span>
}

function isPending(status: JobStatus) {
  return status === 'received' || status === 'queued' || status === 'processing'
}

function StudioIcon({ name, className = '' }: { name: 'spark' | 'upload' | 'gem' | 'person' | 'arrow' | 'check' | 'image'; className?: string }) {
  const paths = {
    spark: 'M12 3l2.3 6.7L21 12l-6.7 2.3L12 21l-2.3-6.7L3 12l6.7-2.3L12 3Z',
    upload: 'M12 16V3m-5 5 5-5 5 5M4 16v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4',
    gem: 'M3 8l4-5h10l4 5-9 13L3 8Zm0 0h18M7 3l5 18 5-18',
    person: 'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM5 21v-2a7 7 0 0 1 14 0v2',
    arrow: 'M4 12h16m-6-6 6 6-6 6',
    check: 'm5 12 4 4L19 6',
    image: 'M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm-1 13 6-6 5 5 3-3 4 4M16 7h.01',
  }
  return <svg className={`studio-icon ${className}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>
}

function PreferenceSummary({ preferences }: { preferences: Preferences }) {
  return (
    <dl className="preference-summary">
      <div><dt>Presentation</dt><dd>{preferences.model_type === 'Product only' ? 'Product only' : `${preferences.model_type} model`}</dd></div>
      {preferences.use_case ? <div><dt>Image use</dt><dd>{preferences.use_case}</dd></div> : preferences.background && <div><dt>Background</dt><dd>{preferences.background}</dd></div>}
      {preferences.model_type !== 'Product only' && <>
        <div><dt>Age range</dt><dd>{preferences.age_range}</dd></div>
        <div><dt>Skin tone</dt><dd>{preferences.skin_tone}</dd></div>
        <div><dt>Outfit</dt><dd>{preferences.outfit}</dd></div>
      </>}
      {preferences.notes && <div><dt>Your wishes</dt><dd>{preferences.notes}</dd></div>}
    </dl>
  )
}

function SelectField({ label, value, options, onChange, disabled = false }: {
  label: string; value: string; options: string[]; onChange: (value: string) => void; disabled?: boolean
}) {
  return (
    <label className="select-field">
      <span>{label}</span>
      <select value={disabled ? '' : value} disabled={disabled} onChange={event => onChange(event.target.value)}>
        {disabled ? <option value="">Not applicable for product-only</option> : options.map(option => <option key={option}>{option}</option>)}
      </select>
    </label>
  )
}

function ExtraWishes({ value, onSave, modelType, disabled }: { value: string; onSave: (value: string) => void; modelType: ModelType; disabled: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [draft, setDraft] = useState(value)
  const suggestions = modelType === 'Product only'
    ? ['A plain cream background', 'Soft light with gentle shadows', 'A festive red backdrop']
    : modelType === 'Female'
      ? ['Bengali bridal styling with a red-and-white sari', 'Tamil festive styling with a silk sari and jasmine flowers', 'Kerala festive styling with a cream-and-gold sari', 'A graceful pose with a natural smile']
      : ['Bengali festive styling with a kurta', 'Tamil festive styling with a silk shirt and veshti', 'Kerala festive styling with a cream-and-gold mundu', 'A relaxed pose with a natural smile']
  return <div className="extra-wishes">
    <button type="button" className="text-button" disabled={disabled} aria-haspopup="dialog" onClick={() => { setDraft(value); dialog.current?.showModal() }}>{value ? 'Edit your extra wishes' : '+ Add extra wishes (optional)'}</button>
    <p className="field-help">{value || 'Want a regional look, a special colour or a different pose? Tell us here.'}</p>
    <dialog ref={dialog} className="profile-dialog wishes-dialog" aria-labelledby="wishes-title" aria-describedby="wishes-help">
      <div className="profile-dialog-heading"><h2 id="wishes-title">Tell us what you would like</h2><button type="button" className="text-button" onClick={() => dialog.current?.close()}>Cancel</button></div>
      <p id="wishes-help">Describe the outfit, regional style, colours, pose or setting. Your jewellery stays the same. Leave this blank if you have no extra wishes.</p>
      <p className="wishes-label">Try an idea below, then make it your own:</p>
      <div className="wishes-suggestions">{suggestions.map(idea => <button type="button" key={idea} onClick={() => setDraft(current => (current ? `${current}; ${idea}` : idea).slice(0, 400))}>{idea}</button>)}</div>
      <label className="wishes-label" htmlFor="wishes-input">Your wishes</label>
      <textarea autoFocus id="wishes-input" value={draft} maxLength={400} rows={5} placeholder="For example: a South Indian festive look, soft light and a gentle smile." onChange={event => setDraft(event.target.value)} />
      <p className="field-help">{draft.length}/400 characters. Ask for styling, not changes to the jewellery.</p>
      <div className="history-preview-actions"><button type="button" className="text-button" onClick={() => setDraft('')}>Clear text</button><button type="button" className="primary-button" onClick={() => { onSave(draft.trim()); dialog.current?.close() }}>Save wishes</button></div>
    </dialog>
  </div>
}

function StudioPage() {
  const { profile, wallet, walletError, refreshWallet, account } = useAuth()
  const inputRef = useRef<HTMLInputElement>(null)
  const reviewRef = useRef<HTMLDivElement>(null)
  const resultRef = useRef<HTMLDivElement>(null)
  const submittingRef = useRef(false)
  const requestKey = useRef(crypto.randomUUID())
  const uploadController = useRef<AbortController | null>(null)
  const [source, setSource] = useState<ImageFile | null>(null)
  const [preferences, setPreferences] = useState<Preferences>(DEFAULT_PREFERENCES)
  const [history, setHistory] = useState<SavedJob[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [catalogJob, setCatalogJob] = useState<SavedJob | null>(null)
  const [previewId, setPreviewId] = useState('')
  const historyDialog = useRef<HTMLDialogElement>(null)
  const [reviewing, setReviewing] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [trackingError, setTrackingError] = useState('')
  const [historyError, setHistoryError] = useState('')
  const [historyReload, setHistoryReload] = useState(0)
  const [mediaError, setMediaError] = useState('')
  const [recheck, setRecheck] = useState(0)
  const [downloading, setDownloading] = useState(false)
  const selectedJob = history.find(job => job.id === selectedId)
  const previewJob = history.find(job => job.id === previewId)
  const trackedId = previewId || selectedId
  const hasModel = preferences.model_type !== 'Product only'
  const previewStyle = BACKGROUNDS.find(item => item.label === selectedJob?.preferences.background)?.key || 'ivory'

  useEffect(() => {
    const dialog = historyDialog.current
    if (!previewId || !dialog) return
    dialog.showModal()
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      dialog.close()
      document.body.style.overflow = previousOverflow
    }
  }, [previewId])

  useEffect(() => () => { if (source?.url) URL.revokeObjectURL(source.url) }, [source?.url])
  useEffect(() => () => uploadController.current?.abort(), [])

  useEffect(() => {
    const controller = new AbortController()
    setHistoryError('')
    void apiFetch('/jobs', { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('History unavailable')
      const jobs = await response.json() as { job_id: string; filename: string; created_at: string; status: JobStatus; preferences: Partial<Preferences> }[]
      if (controller.signal.aborted) return
      const restored = jobs.map(job => ({
        id: job.job_id, filename: job.filename, createdAt: Date.parse(job.created_at) || 0,
        status: job.status, preferences: { ...DEFAULT_PREFERENCES, ...job.preferences, use_case: job.preferences.use_case },
      }))
      setHistory(items => [...items, ...restored.filter(job => !items.some(item => item.id === job.id))].slice(0, 12))
      setSelectedId(current => current || restored[0]?.id || '')
    }).catch(() => {
      if (!controller.signal.aborted) setHistoryError('Your requests could not be loaded. Check your connection and try again.')
    })
    return () => controller.abort()
  }, [historyReload])

  useEffect(() => {
    if (reviewing) reviewRef.current?.focus()
  }, [reviewing])

  useEffect(() => {
    setTrackingError('')
    setMediaError('')
    if (!trackedId) return
    const controller = new AbortController()
    let disposed = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const deadline = setTimeout(() => {
      controller.abort()
      if (!disposed) setTrackingError('This is taking longer than expected. Check again to continue tracking this request.')
    }, 180_000)

    async function poll() {
      try {
        const response = await apiFetch(`/jobs/${trackedId}`, { signal: controller.signal })
        if (!response.ok) {
          throw new Error(response.status === 404
            ? 'This request is no longer available. Choose a photo to create a new one.'
            : 'We could not check your request. Check again when the connection is available.')
        }
        const job: { status: string } = await response.json()
        if (!Object.hasOwn(STATUS_LABELS, job.status)) throw new Error('The request status could not be read. Please check again.')
        if (disposed || controller.signal.aborted) return
        const status = job.status as JobStatus
        setHistory(items => items.map(item => item.id === trackedId && item.status !== status ? { ...item, status } : item))
        if (isPending(status)) timer = setTimeout(poll, 2000)
        else { clearTimeout(deadline); void refreshWallet() }
      } catch (err) {
        if (disposed || controller.signal.aborted) return
        clearTimeout(deadline)
        setTrackingError(err instanceof Error && err.message !== 'Failed to fetch'
          ? err.message : 'Connection lost. Your request may still be running. Check again without uploading twice.')
      }
    }
    void poll()
    return () => {
      disposed = true
      controller.abort()
      clearTimeout(timer)
      clearTimeout(deadline)
    }
  }, [trackedId, recheck, refreshWallet])

  function updatePreference(key: keyof Preferences, value: string) {
    setPreferences(current => ({ ...current, [key]: value }))
    setReviewing(false)
    setError('')
    requestKey.current = crypto.randomUUID()
  }

  function acceptFile(file?: File) {
    if (!file || submittingRef.current) return
    setError('')
    if (!ALLOWED_TYPES.includes(file.type)) {
      setError('Choose a JPG, PNG, or WebP photo.')
      return
    }
    if (file.size === 0 || file.size > MAX_FILE_SIZE) {
      setError(file.size === 0 ? 'This file is empty. Choose another photo.' : 'Choose a photo smaller than 10 MB.')
      return
    }
    requestKey.current = crypto.randomUUID()
    setSource({ file, url: URL.createObjectURL(file) })
    setReviewing(false)
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    acceptFile(event.target.files?.[0])
    event.target.value = ''
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    acceptFile(event.dataTransfer.files?.[0])
  }

  function reviewRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (source && !submittingRef.current) setReviewing(true)
  }

  async function generatePreview() {
    if (!source || submittingRef.current) return
    submittingRef.current = true
    setSubmitting(true)
    setError('')
    const controller = new AbortController()
    uploadController.current = controller
    const timeout = setTimeout(() => controller.abort(), 30_000)
    try {
      const formData = new FormData()
      formData.append('image', source.file)
      const requestPreferences = hasModel ? preferences : {
        model_type: preferences.model_type, use_case: preferences.use_case || 'Product catalog', notes: preferences.notes || '',
      }
      formData.append('preferences', JSON.stringify(requestPreferences))
      const response = await apiFetch(`/jobs`, { method: 'POST', headers: { 'Idempotency-Key': requestKey.current }, body: formData, signal: controller.signal })
      if (!response.ok) {
        if (response.status === 402) void refreshWallet()
        const body = await response.json().catch(() => null)
        throw new Error(typeof body?.detail === 'string' ? body.detail
          : response.status === 422 ? 'Check your preferences and choose a supported image.'
            : 'Your upload could not be accepted. Please try again shortly.')
      }
      const job = await response.json() as { job_id: string }
      void refreshWallet()
      if (!/^[\da-f-]{36}$/i.test(job.job_id)) throw new Error('The upload response was incomplete. Please check your connection.')
      const saved: SavedJob = {
        id: job.job_id, filename: source.file.name, createdAt: Date.now(),
        status: 'received', preferences: { ...preferences },
      }
      setHistory(items => [saved, ...items].slice(0, 12))
      setConfirmDelete(false)
      setSelectedId(saved.id)
      setReviewing(false)
      requestKey.current = crypto.randomUUID()
      resultRef.current?.focus()
      resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    } catch (err) {
      setError(controller.signal.aborted
        ? 'The upload could not be confirmed. Check your connection before submitting again.'
        : err instanceof Error && err.message !== 'Failed to fetch'
          ? err.message : 'Cannot connect to the service. Check your connection and try again.')
    } finally {
      clearTimeout(timeout)
      submittingRef.current = false
      setSubmitting(false)
    }
  }

  async function deleteSelectedRequest() {
    if (!selectedJob || deleting) return
    setDeleting(true)
    setMediaError('')
    try {
      const response = await apiFetch(`/jobs/${selectedJob.id}`, { method: 'DELETE' })
      if (!response.ok && response.status !== 404) throw new Error('Deletion failed')
      setHistory(items => items.filter(job => job.id !== selectedJob.id))
      setSelectedId('')
      setConfirmDelete(false)
    } catch {
      setMediaError('This request could not be deleted. Please try again.')
    } finally {
      setDeleting(false)
    }
  }

  async function downloadOutput(job = selectedJob) {
    if (!job || job.status !== 'completed' || downloading) return
    setDownloading(true)
    setMediaError('')
    try {
      const response = await apiFetch(`/jobs/${job.id}/result`)
      if (!response.ok) throw new Error('The image could not be downloaded. Please try again.')
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement('a')
      link.href = url
      link.download = 'jewel-studio-catalog.png'
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch {
      setMediaError('The image could not be downloaded. Check your connection and try again.')
    } finally {
      setDownloading(false)
    }
  }

  const statusMessage = !selectedJob ? 'Your catalog image will appear here'
    : selectedJob.status === 'mock_completed' ? 'Preview mode complete'
      : selectedJob.status === 'failed' ? 'We could not create this image'
        : selectedJob.status === 'processing' ? 'Creating your catalog image'
          : 'Your request is queued'

  return (
    <main className="app-shell">
      <SiteHeader studio />
      <div className="dashboard-layout">
        <aside className="dashboard-sidebar" aria-label="Image generation navigation">
          <p className="sidebar-label">YOUR WORKSPACE</p>
          <a className="sidebar-link active" href="#studio" aria-current="location"><StudioIcon name="spark" />Create an image</a>
          <a className="sidebar-link" href="#requests"><StudioIcon name="image" />Recent requests</a>
          <a className="sidebar-link" href="/business/catalog" target="_blank" rel="noopener noreferrer"><StudioIcon name="gem" />My shop catalog ↗</a>
          {account?.shop && <a className="sidebar-link" href={shopPreviewUrl()} target="_blank" rel="noopener noreferrer"><StudioIcon name="image" />Preview my shop ↗</a>}
          <a className="sidebar-link" href="/"><StudioIcon name="gem" />Back to home</a>
          <div className="workspace-summary">
            <h2>Your account</h2>
            <dl><div><dt>Recent requests</dt><dd>{history.length}</dd></div><div><dt>Images ready</dt><dd>{history.filter(job => job.status === 'completed').length}</dd></div></dl>
            <p>Your requests and profile are saved in your account.</p>
          </div>
        </aside>
        <div className="dashboard-content">
      <section className="workspace-intro" id="studio" aria-labelledby="studio-heading"><div><p className="dashboard-greeting">{(profile?.name || '').trim() ? `Hi, ${(profile?.name || '').trim().split(/\s+/)[0]}.` : 'Hi there.'}</p><h1 id="studio-heading">Create your catalog image</h1></div><p>You bring the jewelry.<br />We help set the scene.</p></section>
      <section className="studio-shop-bridge" aria-label="Your image and shop catalog"><div><strong>Create it. Add it. See it in your shop.</strong><p>When your image is ready, choose its category with Add to my shop app. Preview your catalog anytime in a new tab.</p></div><div className="suite-actions"><a className="secondary-button" href="/business/catalog" target="_blank" rel="noopener noreferrer">My shop catalog ↗</a>{account?.shop && <a className="hero-link" href={shopPreviewUrl()} target="_blank" rel="noopener noreferrer">Preview my shop ↗</a>}</div></section>
      <ol className="flow-steps" aria-label="Your progress"><li className={source ? 'complete' : 'current'} aria-current={!source ? 'step' : undefined}><span>{source ? <StudioIcon name="check" /> : '01'}</span>Upload your photo</li><li className={source && !reviewing ? 'current' : ''} aria-current={source && !reviewing ? 'step' : undefined}><span>02</span>Set the direction</li><li className={reviewing ? 'current' : ''} aria-current={reviewing ? 'step' : undefined}><span>03</span>Review & create</li></ol>
      <section className="workspace" aria-label="Catalog generator">
        <form className="panel upload-panel" onSubmit={reviewRequest}>
          <div className="panel-heading"><div><span className="step">01</span><h2>Photo & direction</h2></div><span className="subtle-label">THE BRIEF</span></div>
          <fieldset className="form-fields" disabled={submitting}>
            <legend className="sr-only">Photo and catalog preferences</legend>
            <div className={`dropzone ${source ? 'has-image' : ''}`} onDragOver={event => event.preventDefault()} onDrop={onDrop}>
              {source ? <>
                <img className="source-preview" src={source.url} alt="Selected jewelry photo" />
                <div className="file-details"><strong>{source.file.name}</strong><span>{(source.file.size / 1024 / 1024).toFixed(2)} MB</span></div>
                <button type="button" className="text-button" onClick={() => inputRef.current?.click()}>Replace photo</button>
              </> : <>
<span className="upload-symbol"><StudioIcon name="upload" /><span className="upload-spark"><StudioIcon name="spark" /></span></span>
                <strong>Drop your jewelry photo here</strong><span>Use a clear photo with the whole piece visible.</span>
                <button type="button" className="secondary-button" onClick={() => inputRef.current?.click()}>Choose your photo <span aria-hidden="true">+</span></button>
              </>}
              <small>JPG, PNG, WebP Â· Up to 10 MB</small>
              <input ref={inputRef} type="file" aria-label="Upload jewelry photo" accept="image/jpeg,image/png,image/webp" onChange={onFileChange} hidden />
            </div>
            <div className="guided-question-intro"><h3>Your five styling choices</h3><p>Choose the presentation, model age, skin tone, outfit, and intended image use.</p></div>
            <fieldset className="field-block choice-fieldset">
              <legend>How should we show your jewelry?</legend>
              <div className="style-options mode-options">
                {(['Product only', 'Female', 'Male'] as ModelType[]).map(mode => (
                  <label key={mode} className={`mode-option ${preferences.model_type === mode ? 'selected' : ''}`}>
                    <input type="radio" name="model_type" value={mode} checked={preferences.model_type === mode} onChange={() => updatePreference('model_type', mode)} />
                    <StudioIcon name={mode === 'Product only' ? 'gem' : 'person'} />
                    <span className="mode-title">{mode === 'Product only' ? mode : `${mode} model`}</span>
                    <small>{mode === 'Product only' ? 'The piece, in focus' : mode === 'Female' ? 'Worn by a female model' : 'Worn by a male model'}</small>
                    <span className="selection-mark"><StudioIcon name="check" /></span>
                  </label>
                ))}
              </div>
            </fieldset>
            {!hasModel && <p className="model-question-help">Product-only photos use your presentation and image-use choices. Select Female or Male above to enable the three model questions.</p>}
            <div className="guided-fields">
              <SelectField label="What age should the model appear?" value={preferences.age_range} options={['20-25', '25-30', '30-35', '35-40', '40-45', '45-50', '50-55', '55-60', '60+']} disabled={!hasModel} onChange={value => updatePreference('age_range', value)} />
              <SelectField label="Which skin tone do you prefer?" value={preferences.skin_tone} options={['Choose for me', 'Fair', 'Light-medium', 'Medium', 'Deep']} disabled={!hasModel} onChange={value => updatePreference('skin_tone', value)} />
              <SelectField label="What outfit style do you prefer?" value={preferences.outfit} options={['Traditional', 'Modern', 'Formal']} disabled={!hasModel} onChange={value => updatePreference('outfit', value)} />
            </div>
            <div className="field-block">
              <SelectField label="Where will you use this image?" value={preferences.use_case || 'Product catalog'} options={['Product catalog', 'Instagram post', 'WhatsApp sharing']} onChange={value => updatePreference('use_case', value)} />
              <p className="field-help">Catalog: neutral, complete view. Instagram: editorial styling and breathing room. WhatsApp: close framing and clear phone-preview contrast. All exports are square PNGs.</p>
            </div>
          </fieldset>
          <ExtraWishes value={preferences.notes || ''} modelType={preferences.model_type} disabled={submitting} onSave={value => updatePreference('notes', value)} />
          <p className="credit-cost">1 image uses 1 credit. {wallet ? <a href="/wallet">{wallet.balance} credits available</a> : <a href="/wallet">Check your wallet</a>}. Failed requests return the credit. Mock previews are free.</p>
          {walletError && <p className="field-help">{walletError} <a href="/wallet">Open wallet</a></p>}
          {error && <p className="error-message" role="alert">{error}</p>}
          {reviewing ? <div className="review-card" ref={reviewRef} tabIndex={-1}>
            <h3>Review your image request</h3>
            <p className="review-filename">{source?.file.name}</p>
            <PreferenceSummary preferences={preferences} />
            <p className="field-help">Check these choices before starting generation.</p>
            <button type="button" className="primary-button" disabled={submitting} onClick={generatePreview}>{submitting ? 'Uploading photoâ€¦' : 'Confirm & generate'}</button>
            <button type="button" className="text-button edit-button" disabled={submitting} onClick={() => setReviewing(false)}>Back to editing</button>
          </div> : <button type="submit" className="primary-button" disabled={!source || submitting}>Review image request <span aria-hidden="true">â†’</span></button>}
          <p className="prototype-note">One photo, one catalog image. Check jewelry details before publishing your result.</p>
        </form>
        <div className="panel result-panel" ref={resultRef} tabIndex={-1}>
          <div className="panel-heading"><div><span className="step">02</span><h2>The preview</h2></div></div>
          <div className="job-progress" role="status" aria-live="polite">
            {selectedJob && isPending(selectedJob.status) && !trackingError && <span className="spinner" />}
            <strong>{selectedJob ? STATUS_LABELS[selectedJob.status] : 'Your image will appear here'}</strong>
            {selectedJob && <span>{new Date(selectedJob.createdAt).toLocaleString()}</span>}
          </div>
          {trackingError && <div className="tracking-notice" role="alert"><p>{trackingError}</p><button type="button" className="secondary-button" onClick={() => setRecheck(value => value + 1)}>Check status again</button></div>}
          <div className="comparison-grid">
            <figure className="comparison-item">
              <figcaption>Original photo</figcaption>
              <div className="comparison-stage original-stage">
                {selectedJob ? <PrivateImage path={`/jobs/${selectedJob.id}/source`} reload={recheck} alt="Original jewelry for this request" onError={() => setMediaError('The original photo is unavailable. Check your connection or upload the photo again.')} />
                  : source ? <img src={source.url} alt="Selected original jewelry" /> : <span className="original-placeholder"><StudioIcon name="image" /><strong>The starting point</strong><small>Your photo belongs here.</small></span>}
              </div>
            </figure>
            <figure className="comparison-item">
              <figcaption>Catalog result</figcaption>
              <div className={`comparison-stage preview-stage ${previewStyle}`}>
                {selectedJob?.status === 'completed'
                  ? <PrivateImage path={`/jobs/${selectedJob.id}/result`} reload={recheck} alt="Generated jewelry catalog result" onError={() => setMediaError('The generated image could not be loaded. Check your connection and check status again.')} />
                  : <div className="empty-preview"><span className="preview-gem"><StudioIcon name="spark" /></span><strong>{statusMessage}</strong><span>
                    {selectedJob?.status === 'mock_completed' ? 'Your photo and choices were processed. Image generation is not enabled in this preview.'
                      : selectedJob?.status === 'failed' ? 'Choose your photo again, review your preferences, and submit a new request.'
                        : selectedJob && isPending(selectedJob.status) ? 'You can refresh this page and return to your request.'
                          : 'Upload a photo and review your choices to begin.'}
                  </span></div>}
              </div>
            </figure>
          </div>
          {mediaError && <p role="alert" className="error-message">{mediaError} <button type="button" className="text-button" onClick={() => setRecheck(value => value + 1)}>Reload images</button></p>}
          {selectedJob && !isPending(selectedJob.status) && <div className="delete-request">
            {confirmDelete ? <><p>Delete this request and its photos? This removes it from your account.</p><button type="button" className="secondary-button" disabled={deleting} onClick={deleteSelectedRequest}>{deleting ? 'Deleting...' : 'Confirm deletion'}</button><button type="button" className="text-button" onClick={() => setConfirmDelete(false)} disabled={deleting}>Keep request</button></> : <button type="button" className="text-button" onClick={() => setConfirmDelete(true)}>Delete this request</button>}
          </div>}
          {selectedJob && <div className="request-details"><h3>Request details</h3><PreferenceSummary preferences={selectedJob.preferences} /><details><summary>Request ID</summary><code>{selectedJob.id}</code></details></div>}
          <div className="result-footer"><div><strong>{selectedJob?.status === 'completed' ? 'Compare the details before use' : 'Your jewellery comes first'}</strong><span>{selectedJob?.status === 'completed' ? 'Check stones, settings, shape, and metal color.' : 'Your result will appear above when ready.'}</span></div><button type="button" className="download-button" disabled={selectedJob?.status !== 'completed' || downloading} onClick={() => void downloadOutput()}>{downloading ? 'Downloadingâ€¦' : 'Download PNG'}</button></div>
          {selectedJob?.status === 'completed' && <button type="button" className="primary-button add-to-shop-button" onClick={() => setCatalogJob(selectedJob)}>Add to my shop app</button>}
        </div>
      </section>
      <section className="panel history-panel" id="requests" aria-labelledby="history-heading">
        <div className="panel-heading"><div><span className="step">03</span><h2 id="history-heading">Recent requests</h2></div><span className="subtle-label">Your account</span></div>
        <p className="field-help">Your latest 12 requests are saved in your account. Select one to check its status or view its image.</p>
        {history.length === 0 && <p className="history-empty">Your requests will appear here after you make your first image request.</p>}
        <div className="history-list">{history.map(job => <button type="button" className={`history-item ${selectedId === job.id ? 'selected' : ''}`} key={job.id} aria-pressed={selectedId === job.id} disabled={submitting} aria-haspopup="dialog" onClick={() => { setMediaError(''); setPreviewId(job.id); setRecheck(value => value + 1) }}><span><strong>{job.filename}</strong><small>{job.preferences.model_type} Â· {job.preferences.background} Â· {new Date(job.createdAt).toLocaleDateString()}</small></span><span className="history-status">{STATUS_LABELS[job.status]}</span></button>)}</div>
      </section>
      <dialog ref={historyDialog} className="history-preview-dialog" aria-labelledby="history-preview-title" onClose={() => setPreviewId('')} onClick={event => { if (event.target === event.currentTarget) historyDialog.current?.close() }}>
        {previewJob && <>
          <div className="profile-dialog-heading"><div><span className="eyebrow">Request preview</span><h2 id="history-preview-title">{previewJob.filename}</h2></div><button type="button" className="text-button" autoFocus onClick={() => historyDialog.current?.close()}>Close</button></div>
          <p>{STATUS_LABELS[previewJob.status]} | {new Date(previewJob.createdAt).toLocaleString()}</p>
          <div className="history-preview-images">
            <figure><figcaption>Original photo</figcaption><PrivateImage path={`/jobs/${previewJob.id}/source`} reload={recheck} alt="Original jewellery photo" onError={() => setMediaError('The original photo could not be loaded. Try loading the preview again.')} /></figure>
            <figure><figcaption>Catalog image</figcaption>{previewJob.status === 'completed'
              ? <PrivateImage path={`/jobs/${previewJob.id}/result`} reload={recheck} alt="Generated jewellery image preview" onError={() => setMediaError('The result could not be loaded. Try loading the preview again.')} />
              : <p role="status">{previewJob.status === 'mock_completed' ? 'Preview mode processed your brief; no image was generated.' : previewJob.status === 'failed' ? 'Generation failed. No image is available to download.' : 'Your image is still being processed. This preview will update when ready.'}</p>}</figure>
          </div>
          <PreferenceSummary preferences={previewJob.preferences} />
          {(mediaError || trackingError) && <p className="error-message" role="alert">{mediaError || trackingError}</p>}
          <div className="history-preview-actions"><button type="button" className="text-button" onClick={() => { setMediaError(''); setRecheck(value => value + 1) }}>Reload preview</button>{previewJob.status === 'completed' && <button type="button" className="primary-button" onClick={() => setCatalogJob(previewJob)}>Add to my shop app</button>}<button type="button" className="download-button" disabled={previewJob.status !== 'completed' || downloading} onClick={() => void downloadOutput(previewJob)}>{downloading ? 'Downloading...' : 'Download PNG'}</button></div>
        </>}
      </dialog>
      {catalogJob && <AddToShop key={catalogJob.id} job={catalogJob} onClose={() => setCatalogJob(null)}><PrivateImage path={`/jobs/${catalogJob.id}/result`} reload={recheck} alt="Generated jewellery image to add to the shop" onError={() => setMediaError('Image preview is unavailable. Please reload the result.')} /></AddToShop>}
      {historyError && <p className="error-message" role="alert">{historyError} <button className="text-button" onClick={() => setHistoryReload(value => value + 1)}>Reload requests</button></p>}
        </div>
      </div>
      <SiteFooter />
    </main>
  )
}

function StylingPhoto({ index, alt, priority = false }: { index: number; alt: string; priority?: boolean }) {
  const photos = [
    [678, 487, 130, 8, 393, 458], [526, 453, 17, 0, 438, 438],
    [552, 303, 53, 13, 436, 284], [325, 457, 28, 0, 258, 457],
  ]
  const [width, height, x, y, cropWidth, cropHeight] = photos[index - 1]
  return <div className="reference-photo" style={{ aspectRatio: `${cropWidth} / ${cropHeight}` }}>
    <img src={`/images/style-example-${index}.png`} alt={alt} loading={priority ? 'eager' : 'lazy'} style={{ width: `${width / cropWidth * 100}%`, height: `${height / cropHeight * 100}%`, left: `${-x / cropWidth * 100}%`, top: `${-y / cropHeight * 100}%` }} />
  </div>
}

function LandingPage() {
  useEffect(() => {
    function focusSection(hash: string, smooth: boolean) {
      const section = document.getElementById(hash.slice(1))
      if (!section) return
      section.focus({ preventScroll: true })
      const behavior = smooth && !window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'smooth' : 'instant'
      if (hash === '#plans') {
        const grid = section.querySelector<HTMLElement>('.plan-grid')
        const cards = grid?.querySelector<HTMLElement>('.plan-card')
        const target = cards ? (window.matchMedia('(max-width: 760px)').matches ? cards : grid!) : section.querySelector<HTMLElement>('.plans-intro') || section
        const headerHeight = document.querySelector('.site-header')?.getBoundingClientRect().height || 0
        const availableHeight = Math.max(0, window.innerHeight - headerHeight - 32)
        const rect = target.getBoundingClientRect()
        const offset = headerHeight + 16 + Math.max(0, (availableHeight - rect.height) / 2)
        window.scrollTo({ top: Math.max(0, window.scrollY + rect.top - offset), behavior })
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
    const onPlansReady = () => { if (window.location.hash === '#plans') focusSection('#plans', false) }
    const frame = requestAnimationFrame(onHash)
    document.addEventListener('click', navigate)
    window.addEventListener('hashchange', onHash)
    window.addEventListener('popstate', onHash)
    window.addEventListener('jewel-plans-ready', onPlansReady)
    return () => { cancelAnimationFrame(frame); document.removeEventListener('click', navigate); window.removeEventListener('hashchange', onHash); window.removeEventListener('popstate', onHash); window.removeEventListener('jewel-plans-ready', onPlansReady) }
  }, [])
  return (
    <main className="app-shell landing-page">
      <SiteHeader />
      <section className="hero" id="top" tabIndex={-1}>
        <div className="hero-content">
          <p className="eyebrow"><span /> JEWELLERY PHOTOS, MADE SIMPLE</p>
          <h1>Your jewellery.<br />A whole new<br />look.</h1>
          <p className="hero-copy">Start with a photo of your piece. Choose a clean product photo or show it worn by a model. Make images for your catalog, Instagram or WhatsApp.</p>
          <div className="hero-actions"><a className="hero-cta" href="/studio">Create an image</a><a className="hero-link" href="#how-it-works">See the 3 steps</a></div>
          <div className="hero-footnote"><span className="mini-gem"><StudioIcon name="gem" /></span><p>Your piece comes first.<br /><strong>Check every detail before sharing.</strong></p></div>
        </div>
        <div className="hero-reference-mosaic">
          <figure className="hero-model-reference"><img className="hero-generated-model" src="/images/example-model-result.png" alt="Our generated model image showing the gold jewellery worn with a cream sari" fetchPriority="high" /></figure>
          <figure className="hero-detail-reference"><StylingPhoto index={2} alt="Smiling model wearing a gold necklace and earrings" priority /><figcaption>A natural smile. A closer look.</figcaption></figure>
        </div>
      </section>
      <section className="process-section" id="how-it-works" tabIndex={-1} aria-labelledby="process-heading">
        <div className="process-heading"><p className="eyebrow">HOW IT WORKS</p><h2 id="process-heading">One photo. Three simple steps.</h2><p>For example, turn a necklace photo into an image of it being worn.</p></div>
        <ol className="process-cards">
          <li><div className="process-visual"><img className="process-example-photo" src="/images/example-jewellery-upload.webp" alt="Original gold jewellery set on a display" loading="lazy" /></div><div className="process-copy"><span className="process-number">01 / UPLOAD</span><h3>Add your jewellery photo</h3><p>Use a clear JPEG, PNG or WebP, up to 10 MB. Keep the whole piece in view.</p><p className="process-example">Example: this gold jewellery set on a display.</p></div></li>
          <li><div className="process-visual process-choices" aria-label="Example image choices"><span className="choice-example">Female model</span><span className="choice-example">Age 25-30</span><span className="choice-example">Medium skin tone</span><span className="choice-example">Traditional outfit</span><span className="choice-example">Instagram post</span><small>Prefer no model? Choose Product only.</small></div><div className="process-copy"><span className="process-number">02 / CHOOSE</span><h3>Pick the look</h3><p>Choose a model or product-only photo, then where you want to share it.</p><p className="process-example">Example: a traditional look for Instagram.</p></div></li>
          <li><div className="process-visual"><img className="process-example-photo" src="/images/example-model-result.png" alt="Example image of the jewellery worn with a cream sari" loading="lazy" /><span className="example-image-label">Example result</span></div><div className="process-copy"><span className="process-number">03 / CHECK & SAVE</span><h3>Preview, then download</h3><p>Review your choices and create. Compare the image with your photo, then save the PNG.</p><p className="process-example">Check the stones, shape and colour before sharing.</p></div></li>
        </ol>
        <div className="process-bottom"><p>Upload and result examples supplied by you. Check each result against your original photo. In preview mode, no new image is made.</p><a className="hero-cta" href="/studio">Try it with your photo</a></div>
      </section>
      <section className="explore-section" id="gallery" tabIndex={-1} aria-labelledby="gallery-heading">
        <div className="section-heading"><div><p className="eyebrow">FIND YOUR LOOK</p><h2 id="gallery-heading">Let your jewellery shine.</h2></div><a className="hero-link" href="/studio">Create your own image</a></div>
        <p className="reference-gallery-note">Styling examples you shared. Your result will depend on your photo and choices.</p>
        <div className="reference-gallery new-style-gallery">
          <figure><StylingPhoto index={2} alt="Gold jewellery with a bright, natural smile" /><figcaption><span>Bright & natural</span><span>Soft light and a relaxed smile.</span></figcaption></figure>
          <figure><StylingPhoto index={3} alt="Model in a red sari wearing gold jewellery against a dark backdrop" /><figcaption><span>Rich & traditional</span><span>Warm colours that let gold stand out.</span></figcaption></figure>
          <figure><img className="gallery-result-photo" src="/images/example-model-result.png" alt="Gold jewellery worn with a cream silk sari" loading="lazy" /><figcaption><span>Simple & elegant</span><span>A clear view of your jewellery.</span></figcaption></figure>
        </div>
        <div className="gallery-invitation"><p>Your jewellery, worn by a model or shown on its own.</p><a className="hero-cta" href="/studio">Choose your look</a></div>
      </section>
      <aside className="small-style-example" aria-label="More styling ideas"><figure><StylingPhoto index={4} alt="Gold necklaces worn with a pink sari, shown at a smaller size" /><figcaption>Styling example</figcaption></figure><div><p className="eyebrow">ANOTHER LOOK TO TRY</p><h2>Soft colour. Warm gold.</h2><p>A pink sari and gentle light for a festive look.</p><a className="hero-link" href="/studio">Try your own style</a></div></aside>
      <PlansSection />
      <section className="pilot-section" id="access" aria-labelledby="access-heading"><div><p className="eyebrow">EARLY ACCESS</p><h2 id="access-heading">Start with one piece.</h2><p>Sign in to keep your photos and requests together. Image creation is available when the studio has live generation enabled.</p></div><a className="hero-cta" href="/studio">Generate image</a></section>
      <SiteFooter />
    </main>
  )
}

function PrivacyPage() {
  return <main className="app-shell"><SiteHeader /><article className="privacy-page">
    <p className="eyebrow">JEWEL STUDIO PREVIEW</p><h1>Your photos and account</h1>
    <h2>What we store</h2><p>Your account profile, jewelry photos, styling preferences, request status, and any generated results are used to provide your workspace. Firebase handles sign-in. The backend uses Supabase for account records and private file storage.</p>
    <h2>Image processing</h2><p>The current preview assembles an image brief in mock mode. When live generation is enabled, your photo and selected preferences are sent to the image-generation provider to produce a result.</p>
    <h2>Access and deletion</h2><p>Your photos and results are available through your signed-in account. Use Delete this request in Generate image to remove a finished request from your account. Private-file cleanup runs periodically while the service is active. Shared files remain available to other requests that still use them.</p>
    <h2>Retention</h2><p>New preview requests are scheduled for removal after 30 days. Cleanup can be delayed while the free hosting service is asleep. Historical imports and backup copies are managed separately by the studio operator. For account deletion or questions about these copies, contact the person who invited you to the preview.</p>
    <h2>Your shop and customer details</h2><p>Shop owners link Google and verify a phone number. We store their shop name, verified contact details and onboarding consent to manage the shop. Customers can browse without signing up. To save favourites or request a callback, customers verify a phone and agree to share their name and number with that shop and Jewel Studio. Shops can see only their own customers; authorised platform administrators can see platform leads. Promotional messages require a separate optional opt-in.</p>
    <h2>Published catalogs</h2><p>Publishing a product creates a separate catalog image. Deleting a generation request or its history does not remove a published catalog image. Unpublish products and collections from Catalog, or unpublish your shop from My shop, to stop new public access. Images already downloaded by someone else cannot be recalled.</p>
    <h2>Your credits</h2><p>New shop owners receive 10 welcome credits once, after Google and phone verification and shop setup. Customer signup does not receive credits. Existing balances are kept. We save your credit balance and activity in your account. Deleting an image does not delete this activity or return the credit for a completed image. For removal of shop, customer or account records, contact the shop or the person who invited you. These records stay until the operator processes removal; generation-history cleanup does not remove them.</p>
    <h2>Browser storage</h2><p>Firebase uses browser storage to keep you signed in. A pending email address may be kept in the current browser tab to finish email-link sign-in.</p>
    <a className="hero-cta" href="/studio">Generate an image</a>
  </article><SiteFooter /></main>
}

export default function App() {
  const { user, loading, verified, account, accountError, refreshAccount } = useAuth()
  const signIn = window.location.pathname.replace(/\/+$/, '') === '/signin'
  const studio = window.location.pathname.replace(/\/+$/, '') === '/studio'
  const walletPage = window.location.pathname.replace(/\/+$/, '') === '/wallet'
  const plansPage = window.location.pathname.replace(/\/+$/, '') === '/plans'
  const business = window.location.pathname.startsWith('/business') || window.location.pathname === '/admin/leads'
  const shopPage = window.location.pathname.startsWith('/shop/')
  useEffect(() => {
    document.title = walletPage ? 'Your wallet | Jewel Studio' : plansPage ? 'Credit plans | Jewel Studio' : studio ? 'Create a catalog image | Jewel Studio' : 'Jewel Studio | Jewelry catalog photography'
  }, [studio, walletPage, plansPage])
  if (window.location.pathname.replace(/\/+$/, '') === '/privacy') return <PrivacyPage />
  if (shopPage) return <Suspense fallback={<p role="status">Opening the shop...</p>}><Storefront /></Suspense>
  if (plansPage) return <PlansPage />
  if (signIn || ((studio || walletPage || business) && (loading || !user || !verified))) return <AuthPage />
  if (business) return <BusinessView />
  if ((studio || walletPage) && !account) return <main className="app-shell"><SiteHeader /><p role="status">{accountError || 'Loading your shop access...'}</p>{accountError && <button className="secondary-button" onClick={() => void refreshAccount()}>Try again</button>}</main>
  if ((studio || walletPage) && !account?.studio_access) return <BusinessView />
  if (walletPage) return <WalletPage key={user!.uid} />
  return studio ? <StudioPage key={user!.uid} /> : <LandingPage />
}
