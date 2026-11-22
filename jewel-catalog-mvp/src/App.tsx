import {
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
  useEffect,
  useRef,
  useState,
} from 'react'
import { SiteHeader, SiteFooter } from './SiteChrome'
import { useAuth } from './AuthContext'
import { AuthPage } from './AuthPage'
import { apiFetch } from './api'

type ModelType = 'Product only' | 'Female' | 'Male'
type Preferences = {
  model_type: ModelType
  background?: string
  use_case?: string
  age_range: string
  skin_tone: string
  outfit: string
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
  model_type: 'Product only', use_case: 'Product catalog', age_range: 'Young adult',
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

function StudioPage() {
  const { profile } = useAuth()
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
  const hasModel = preferences.model_type !== 'Product only'
  const previewStyle = BACKGROUNDS.find(item => item.label === selectedJob?.preferences.background)?.key || 'ivory'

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
    if (!selectedId) return
    const controller = new AbortController()
    let disposed = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const deadline = setTimeout(() => {
      controller.abort()
      if (!disposed) setTrackingError('This is taking longer than expected. Check again to continue tracking this request.')
    }, 180_000)

    async function poll() {
      try {
        const response = await apiFetch(`/jobs/${selectedId}`, { signal: controller.signal })
        if (!response.ok) {
          throw new Error(response.status === 404
            ? 'This request is no longer available. Choose a photo to create a new one.'
            : 'We could not check your request. Check again when the connection is available.')
        }
        const job: { status: string } = await response.json()
        if (!Object.hasOwn(STATUS_LABELS, job.status)) throw new Error('The request status could not be read. Please check again.')
        if (disposed || controller.signal.aborted) return
        const status = job.status as JobStatus
        setHistory(items => items.map(item => item.id === selectedId && item.status !== status ? { ...item, status } : item))
        if (isPending(status)) timer = setTimeout(poll, 2000)
        else clearTimeout(deadline)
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
  }, [selectedId, recheck])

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
        model_type: preferences.model_type, use_case: preferences.use_case || 'Product catalog',
      }
      formData.append('preferences', JSON.stringify(requestPreferences))
      const response = await apiFetch(`/jobs`, { method: 'POST', headers: { 'Idempotency-Key': requestKey.current }, body: formData, signal: controller.signal })
      if (!response.ok) {
        const body = await response.json().catch(() => null)
        throw new Error(typeof body?.detail === 'string' ? body.detail
          : response.status === 422 ? 'Check your preferences and choose a supported image.'
            : 'Your upload could not be accepted. Please try again shortly.')
      }
      const job = await response.json() as { job_id: string }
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

  async function downloadOutput() {
    if (!selectedJob || selectedJob.status !== 'completed' || downloading) return
    setDownloading(true)
    setMediaError('')
    try {
      const response = await apiFetch(`/jobs/${selectedJob.id}/result`)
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
        <aside className="dashboard-sidebar" aria-label="Dashboard navigation">
          <p className="sidebar-label">YOUR WORKSPACE</p>
          <a className="sidebar-link active" href="#studio" aria-current="location"><StudioIcon name="spark" />Create an image</a>
          <a className="sidebar-link" href="#requests"><StudioIcon name="image" />Recent requests</a>
          <a className="sidebar-link" href="/"><StudioIcon name="gem" />Back to home</a>
          <div className="workspace-summary">
            <h2>Your account</h2>
            <dl><div><dt>Recent requests</dt><dd>{history.length}</dd></div><div><dt>Images ready</dt><dd>{history.filter(job => job.status === 'completed').length}</dd></div></dl>
            <p>Your requests and profile are saved in your account.</p>
          </div>
        </aside>
        <div className="dashboard-content">
      <section className="workspace-intro" id="studio" aria-labelledby="studio-heading"><div><p className="dashboard-greeting">{(profile?.name || '').trim() ? `Hi, ${(profile?.name || '').trim().split(/\s+/)[0]}.` : 'Hi there.'}</p><h1 id="studio-heading">Create your catalog image</h1></div><p>You bring the jewelry.<br />We help set the scene.</p></section>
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
              <small>JPG, PNG, WebP · Up to 10 MB</small>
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
                    <small>{mode === 'Product only' ? 'The piece, in focus' : mode === 'Female' ? 'A feminine perspective' : 'A masculine perspective'}</small>
                    <span className="selection-mark"><StudioIcon name="check" /></span>
                  </label>
                ))}
              </div>
            </fieldset>
            {!hasModel && <p className="model-question-help">Product-only photos use your presentation and image-use choices. Select Female or Male above to enable the three model questions.</p>}
            <div className="guided-fields">
              <SelectField label="What age should the model appear?" value={preferences.age_range} options={['Young adult', 'Mature adult']} disabled={!hasModel} onChange={value => updatePreference('age_range', value)} />
              <SelectField label="Which skin tone do you prefer?" value={preferences.skin_tone} options={['Choose for me', 'Fair', 'Light-medium', 'Medium', 'Deep']} disabled={!hasModel} onChange={value => updatePreference('skin_tone', value)} />
              <SelectField label="What outfit style do you prefer?" value={preferences.outfit} options={['Traditional', 'Contemporary', 'Formal']} disabled={!hasModel} onChange={value => updatePreference('outfit', value)} />
            </div>
            <div className="field-block">
              <SelectField label="Where will you use this image?" value={preferences.use_case || 'Product catalog'} options={['Product catalog', 'Instagram post', 'WhatsApp sharing']} onChange={value => updatePreference('use_case', value)} />
              <p className="field-help">This guides framing and composition for where your customers will see it.</p>
            </div>
          </fieldset>
          {error && <p className="error-message" role="alert">{error}</p>}
          {reviewing ? <div className="review-card" ref={reviewRef} tabIndex={-1}>
            <h3>Review your image request</h3>
            <p className="review-filename">{source?.file.name}</p>
            <PreferenceSummary preferences={preferences} />
            <p className="field-help">Check these choices before starting generation.</p>
            <button type="button" className="primary-button" disabled={submitting} onClick={generatePreview}>{submitting ? 'Uploading photo…' : 'Confirm & generate'}</button>
            <button type="button" className="text-button edit-button" disabled={submitting} onClick={() => setReviewing(false)}>Back to editing</button>
          </div> : <button type="submit" className="primary-button" disabled={!source || submitting}>Review image request <span aria-hidden="true">→</span></button>}
          <p className="prototype-note">One photo, one catalog image. Check jewelry details before publishing your result.</p>
        </form>
        <div className="panel result-panel" ref={resultRef} tabIndex={-1}>
          <div className="panel-heading"><div><span className="step">02</span><h2>The preview</h2></div></div>
          <div className="job-progress" role="status" aria-live="polite">
            {selectedJob && isPending(selectedJob.status) && !trackingError && <span className="spinner" />}
            <strong>{selectedJob ? STATUS_LABELS[selectedJob.status] : 'A new perspective awaits'}</strong>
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
          {selectedJob && <div className="request-details"><h3>Request details</h3><PreferenceSummary preferences={selectedJob.preferences} /><details><summary>Tracking reference</summary><code>{selectedJob.id}</code></details></div>}
          <div className="result-footer"><div><strong>{selectedJob?.status === 'completed' ? 'Compare the details before use' : 'Your jewelry stays the focus'}</strong><span>{selectedJob?.status === 'completed' ? 'Check stones, settings, shape, and metal color.' : 'Your result will appear above when ready.'}</span></div><button type="button" className="download-button" disabled={selectedJob?.status !== 'completed' || downloading} onClick={downloadOutput}>{downloading ? 'Downloading…' : 'Download PNG'}</button></div>
        </div>
      </section>
      <section className="panel history-panel" id="requests" aria-labelledby="history-heading">
        <div className="panel-heading"><div><span className="step">03</span><h2 id="history-heading">Recent requests</h2></div><span className="subtle-label">Your account</span></div>
        <p className="field-help">Your latest 12 requests are saved in your account. Select one to check its status or view its image.</p>
        {history.length === 0 && <p className="history-empty">Your requests will appear here after you create your first brief.</p>}
        <div className="history-list">{history.map(job => <button type="button" className={`history-item ${selectedId === job.id ? 'selected' : ''}`} key={job.id} aria-pressed={selectedId === job.id} disabled={submitting} onClick={() => { setConfirmDelete(false); setSelectedId(job.id); setRecheck(value => value + 1) }}><span><strong>{job.filename}</strong><small>{job.preferences.model_type} · {job.preferences.background} · {new Date(job.createdAt).toLocaleDateString()}</small></span><span className="history-status">{STATUS_LABELS[job.status]}</span></button>)}</div>
      </section>
      {historyError && <p className="error-message" role="alert">{historyError} <button className="text-button" onClick={() => setHistoryReload(value => value + 1)}>Reload requests</button></p>}
        </div>
      </div>
      <SiteFooter />
    </main>
  )
}

function ReferencePhoto({ source, crop, alt, priority = false }: {
  source: 'gallery' | 'styling'; crop: [number, number, number, number]; alt: string; priority?: boolean
}) {
  const [x, y, width, height] = crop
  const dimensions = source === 'gallery' ? [1867, 762] : [1882, 846]
  return <div className="reference-photo" style={{ aspectRatio: `${width} / ${height}` }}>
    <img src={`/images/reference-jewelry-${source}.png`} alt={alt} loading={priority ? 'eager' : 'lazy'} fetchPriority={priority ? 'high' : 'auto'} style={{ width: `${dimensions[0] / width * 100}%`, height: `${dimensions[1] / height * 100}%`, left: `${-x / width * 100}%`, top: `${-y / height * 100}%` }} />
  </div>
}

function LandingPage() {
  return (
    <main className="app-shell landing-page">
      <SiteHeader />
      <section className="hero" id="top">
        <div className="hero-content">
          <p className="eyebrow"><span /> A NEW PERSPECTIVE ON PRODUCT PHOTOGRAPHY</p>
          <h1>Your jewelry.<br />Ready for<br />the catalog.</h1>
          <p className="hero-copy">Upload your jewelry photo. Choose a product shot or an adult model, set the styling, and review your catalog image.</p>
          <div className="hero-actions"><a className="hero-cta" href="/studio">Create a catalog image</a><a className="hero-link" href="#how-it-works">See how it works</a></div>
          <div className="hero-footnote"><span className="mini-gem"><StudioIcon name="gem" /></span><p>Made for your craft.<br /><strong>Designed around every detail.</strong></p></div>
        </div>
        <div className="hero-reference-mosaic">
          <figure className="hero-model-reference"><ReferencePhoto source="gallery" crop={[485, 124, 408, 402]} alt="Bridal jewelry styled with a red outfit" priority /><figcaption>Model styling inspiration</figcaption></figure>
          <figure className="hero-detail-reference"><ReferencePhoto source="styling" crop={[262, 455, 570, 304]} alt="Close-up of a gold and pink gemstone earring" /><figcaption>Every detail, in focus.</figcaption></figure>
        </div>
      </section>
      <section className="studio-guide" id="how-it-works" aria-label="How it works">
        <div className="guide-intro"><span className="eyebrow">FROM PHOTO TO FINISH</span><h2>From your photo<br />to a catalog image.</h2></div>
        <div className="guide-item"><div><h3>Start with your piece</h3><p>One clear photo is all you need to begin.</p></div></div>
        <div className="guide-item"><div><h3>Make it your own</h3><p>Choose the setting, styling, and mood.</p></div></div>
        <div className="guide-item"><div><h3>Meet your new image</h3><p>Compare the details. Download your favorite.</p></div></div>
      </section>

      <section className="explore-section" id="gallery" aria-labelledby="gallery-heading">
        <div className="section-heading"><div><p className="eyebrow">INSIDE THE STUDIO</p><h2 id="gallery-heading">Find the setting for your piece.</h2></div><a className="hero-link" href="/studio">Open the dashboard</a></div>
        <p className="reference-gallery-note">Styling references supplied for this website.</p>
        <div className="reference-gallery">
          <figure><ReferencePhoto source="gallery" crop={[51, 124, 408, 376]} alt="Gold necklace and matching earrings on a dark display" /><figcaption><span>Statement sets</span><span>Contrast & detail</span></figcaption></figure>
          <figure><ReferencePhoto source="gallery" crop={[918, 124, 408, 441]} alt="Detailed gold pendant against a clean ivory background" /><figcaption><span>Product portraits</span><span>Light & texture</span></figcaption></figure>
          <figure><ReferencePhoto source="gallery" crop={[1352, 124, 408, 365]} alt="Gold infinity ring on a dark jewelry stand" /><figcaption><span>Everyday pieces</span><span>Shape & finish</span></figcaption></figure>
        </div>
        <div className="gallery-invitation"><p>Choose a product shot or style your piece on an adult model.</p><a className="hero-cta" href="/studio">Create your image brief</a></div>
      </section>
      <section className="pilot-section" id="access" aria-labelledby="access-heading"><div><p className="eyebrow">EARLY ACCESS</p><h2 id="access-heading">Try your first image brief.</h2><p>The studio currently processes photos and preferences in preview mode. Generated images will be available when live generation is enabled.</p></div><a className="hero-cta" href="/studio">Go to dashboard</a></section>
      <SiteFooter />
    </main>
  )
}

function PrivacyPage() {
  return <main className="app-shell"><SiteHeader /><article className="privacy-page">
    <p className="eyebrow">JEWEL STUDIO PREVIEW</p><h1>Your photos and account</h1>
    <h2>What we store</h2><p>Your account profile, jewelry photos, styling preferences, request status, and any generated results are used to provide your workspace. Firebase handles sign-in. The backend uses Supabase for account records and private file storage.</p>
    <h2>Image processing</h2><p>The current preview assembles an image brief in mock mode. When live generation is enabled, your photo and selected preferences are sent to the image-generation provider to produce a result.</p>
    <h2>Access and deletion</h2><p>Your photos and results are available through your signed-in account. Use Delete this request in the dashboard to remove a finished request from your account. Private-file cleanup runs periodically while the service is active. Shared files remain available to other requests that still use them.</p>
    <h2>Retention</h2><p>New preview requests are scheduled for removal after 30 days. Cleanup can be delayed while the free hosting service is asleep. Historical imports and backup copies are managed separately by the studio operator. For account deletion or questions about these copies, contact the person who invited you to the preview.</p>
    <h2>Browser storage</h2><p>Firebase uses browser storage to keep you signed in. A pending email address may be kept in the current browser tab to finish email-link sign-in.</p>
    <a className="hero-cta" href="/studio">Open your dashboard</a>
  </article><SiteFooter /></main>
}

export default function App() {
  const { user, loading, verified } = useAuth()
  const signIn = window.location.pathname.replace(/\/+$/, '') === '/signin'
  const studio = window.location.pathname.replace(/\/+$/, '') === '/studio'
  useEffect(() => {
    document.title = studio ? 'Create a catalog image | Jewel Studio' : 'Jewel Studio | Jewelry catalog photography'
  }, [studio])
  if (window.location.pathname.replace(/\/+$/, '') === '/privacy') return <PrivacyPage />
  if (signIn || (studio && (loading || !user || !verified))) return <AuthPage />
  return studio ? <StudioPage key={user!.uid} /> : <LandingPage />
}
