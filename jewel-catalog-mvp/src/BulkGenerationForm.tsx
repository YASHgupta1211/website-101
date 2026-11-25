import { useEffect, useRef, useState } from 'react'
import { apiFetch } from './api'
import { useAuth } from './AuthContext'
import { ExtraWishes, PreferenceSummary, SelectField } from './GenerationQuestions'
import { DEFAULT_PREFERENCES, type Preferences, type SavedJob, type JobStatus } from './generationTypes'

const OUTPUTS = [
  { id: 'product', title: 'Product photo', description: 'The complete piece in a studio setting', model: 'Product only' },
  { id: 'closeup', title: 'Close-up', description: 'A macro view of stones, settings and texture', model: 'Product only' },
  { id: 'female', title: 'Female model', description: 'Your jewellery worn by an adult female model', model: 'Female' },
  { id: 'male', title: 'Male model', description: 'Your jewellery worn by an adult male model', model: 'Male' },
] as const
type OutputId = typeof OUTPUTS[number]['id']
type Photo = { id: string; file: File; url: string; outputs: Partial<Record<OutputId, Preferences>>; reviewed: boolean }
type BatchResponse = { batch_id: string; upload_complete: boolean; jobs: { job_id: string; batch_id: string; filename: string; created_at: string; status: JobStatus; preferences: Partial<Preferences> }[] }
const LABELS: Record<JobStatus, string> = { received: 'Queued', queued: 'Queued', processing: 'Generating', completed: 'Ready', mock_completed: 'Mock preview complete', failed: 'Failed' }
const pending = (job: SavedJob) => ['received', 'queued', 'processing'].includes(job.status)
const outputName = (preferences: Preferences) => preferences.shot_type === 'Close-up' ? 'Close-up' : preferences.model_type === 'Product only' ? 'Product photo' : preferences.model_type + ' model'
function savedJobs(data: BatchResponse): SavedJob[] {
  if (!data.jobs?.length || data.jobs.some(job => !/^[\da-f-]{36}$/i.test(job.job_id) || !Object.hasOwn(LABELS, job.status))) throw new Error('The batch response could not be read. Check its status before retrying.')
  return data.jobs.map(job => ({ id: job.job_id, batchId: data.batch_id, filename: job.filename,
    createdAt: Date.parse(job.created_at), status: job.status, preferences: { ...DEFAULT_PREFERENCES, ...job.preferences } }))
}

export function BulkGenerationForm(props: {
  initialBatchId?: string; onAccepted: (jobs: SavedJob[]) => void; onUpdate: (jobs: SavedJob[]) => void
  onSelect: (job: SavedJob) => void; onBusyChange: (busy: boolean) => void
}) {
  const { generationMode, wallet, walletError, refreshWallet } = useAuth()
  const callbacks = useRef(props)
  callbacks.current = props
  const [photos, setPhotos] = useState<Photo[]>([])
  const [photoIndex, setPhotoIndex] = useState(0)
  const [outputId, setOutputId] = useState<OutputId>('product')
  const [reviewing, setReviewing] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [uncertain, setUncertain] = useState(false)
  const [batchId, setBatchId] = useState('')
  const [jobs, setJobs] = useState<SavedJob[]>([])
  const [error, setError] = useState('')
  const [trackingError, setTrackingError] = useState('')
  const [recheck, setRecheck] = useState(0)
  const key = useRef(crypto.randomUUID())
  const lock = useRef(false)
  const restored = useRef(false)
  const announced = useRef(new Set<string>())
  const controller = useRef<AbortController | null>(null)
  const urls = useRef(new Set<string>())
  const input = useRef<HTMLInputElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const review = useRef<HTMLDivElement>(null)
  const photo = photos[photoIndex]
  const preferences = photo?.outputs[outputId]
  const total = photos.reduce((count, item) => count + Object.keys(item.outputs).length, 0)
  const frozen = submitting || uncertain

  useEffect(() => {
    callbacks.current.onBusyChange(frozen || photos.length > 0)
    return () => callbacks.current.onBusyChange(false)
  }, [frozen, photos.length])
  useEffect(() => () => { controller.current?.abort(); urls.current.forEach(url => URL.revokeObjectURL(url)) }, [])
  useEffect(() => { if (reviewing) review.current?.focus() }, [reviewing])
  useEffect(() => {
    if (props.initialBatchId && !restored.current && !photos.length && !batchId) {
      restored.current = true
      setBatchId(props.initialBatchId)
    }
  }, [props.initialBatchId, photos.length, batchId])

  useEffect(() => {
    if (!batchId) return
    const abort = new AbortController()
    let stopped = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const deadline = Date.now() + 180_000
    setTrackingError('')
    async function poll() {
      try {
        const response = await apiFetch('/batches/' + batchId, { signal: abort.signal })
        if (!response.ok) throw new Error(response.status === 404 ? 'This batch is not confirmed yet. Retry the same upload safely, or check again.' : 'Batch status is unavailable. Check again without creating a duplicate batch.')
        const data = await response.json() as BatchResponse
        if (stopped) return
        const latest = savedJobs(data)
        setJobs(latest)
        callbacks.current.onUpdate(latest)
        if (!data.upload_complete) {
          setUncertain(true)
          setTrackingError('The photos have not all reached the server. Retry the same upload to finish it safely.')
          return
        }
        setUncertain(false)
        if (!announced.current.has(data.batch_id)) {
          announced.current.add(data.batch_id); callbacks.current.onAccepted(latest); clearPhotos()
        }
        if (latest.some(pending)) {
          if (Date.now() > deadline) setTrackingError('Your batch is still processing. Check again to continue tracking it.')
          else timer = setTimeout(poll, 2500)
        } else void refreshWallet()
      } catch (reason) {
        if (!stopped && !abort.signal.aborted) setTrackingError(reason instanceof Error ? reason.message : 'Check the batch status again.')
      }
    }
    void poll()
    return () => { stopped = true; abort.abort(); clearTimeout(timer) }
  }, [batchId, recheck, refreshWallet])

  function clearPhotos() {
    urls.current.forEach(url => URL.revokeObjectURL(url))
    urls.current.clear()
    setPhotos([]); setPhotoIndex(0)
  }
  function changed() { key.current = crypto.randomUUID(); setReviewing(false); setError('') }
  function addPhotos(files: File[]) {
    if (frozen || batchId || !files.length) return
    if (photos.length + files.length > 10) { setError('Choose up to 10 photos in one batch.'); return }
    const invalid = files.find(file => !['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size === 0 || file.size > 10 * 1024 * 1024)
    if (invalid) { setError(`${invalid.name}: choose a nonempty JPG, PNG or WebP under 10 MB.`); return }
    if ([...photos.map(item => item.file), ...files].reduce((sum, file) => sum + file.size, 0) > 50 * 1024 * 1024) { setError('Choose up to 50 MB of photos in total.'); return }
    changed(); restored.current = true
    const added: Photo[] = files.map(file => {
      const url = URL.createObjectURL(file)
      urls.current.add(url)
      return { id: crypto.randomUUID(), file, url, outputs: { product: { ...DEFAULT_PREFERENCES } }, reviewed: false }
    })
    setPhotos(items => [...items, ...added])
  }
  function updatePhoto(update: (current: Photo) => Photo) {
    if (frozen) return
    changed()
    setPhotos(items => items.map(item => item.id === photo.id ? { ...update(item), reviewed: false } : item))
  }
  function updatePreference(name: keyof Preferences, value: string) {
    updatePhoto(item => ({ ...item, outputs: { ...item.outputs, [outputId]: { ...item.outputs[outputId]!, [name]: value } } }))
  }
  function choosePhoto(index: number) {
    setPhotoIndex(index)
    setOutputId((Object.keys(photos[index].outputs)[0] || 'product') as OutputId)
    heading.current?.focus()
  }
  async function submitBatch() {
    if (lock.current || !photos.length) return
    lock.current = true; setSubmitting(true); setError('')
    const abort = new AbortController()
    controller.current = abort
    const timeout = setTimeout(() => abort.abort(), 120_000)
    let ambiguous = true
    try {
      const body = new FormData()
      if (generationMode) body.append('expected_mode', generationMode)
      photos.forEach(item => body.append('images', item.file))
      body.append('brief', JSON.stringify({ photos: photos.map(item => ({ outputs: Object.values(item.outputs).map(value => value!.model_type === 'Product only'
        ? { model_type: value!.model_type, shot_type: value!.shot_type || 'Standard', use_case: value!.use_case, notes: value!.notes || '' } : value) })) }))
      const response = await apiFetch('/batches', { method: 'POST', headers: { 'Idempotency-Key': key.current }, body, signal: abort.signal })
      if (!response.ok) {
        ambiguous = response.status >= 500 || response.status === 409
        const failure = await response.json().catch(() => null)
        throw new Error(failure?.detail || 'The batch could not be accepted. Check its status before retrying.')
      }
      const data = await response.json() as BatchResponse
      const accepted = savedJobs(data)
      setJobs(accepted); setBatchId(data.batch_id); setUncertain(!data.upload_complete); setReviewing(false)
      announced.current.add(data.batch_id)
      callbacks.current.onAccepted(accepted)
      restored.current = true
      void refreshWallet()
      if (data.upload_complete) clearPhotos()
      setRecheck(value => value + 1)
    } catch (reason) {
      setUncertain(ambiguous)
      if (ambiguous) setBatchId(key.current)
      setError(ambiguous ? 'The upload could not be confirmed. Check submission or retry this same upload; your request reference prevents duplicates.' : reason instanceof Error ? reason.message : 'The upload could not be accepted.')
      void refreshWallet()
    } finally { clearTimeout(timeout); lock.current = false; setSubmitting(false) }
  }

  async function cancelIncomplete() {
    if (lock.current) return
    lock.current = true; setSubmitting(true)
    try {
      const response = await apiFetch('/batches/' + batchId, { method: 'DELETE' })
      if (!response.ok) throw new Error('The upload could not be cancelled. It may already be processing; check its status.')
      const data = await response.json() as BatchResponse
      const cancelled = savedJobs(data)
      setJobs(cancelled); setUncertain(false); setTrackingError(''); setError('The incomplete upload was cancelled. Any reserved credits are returned.')
      callbacks.current.onUpdate(cancelled)
      void refreshWallet()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Check the batch status again.') }
    finally { lock.current = false; setSubmitting(false) }
  }

  return <section className="panel upload-panel bulk-panel" aria-labelledby="bulk-title">
    <div className="panel-heading"><div><span className="step">01</span><h2 id="bulk-title">Photos & image choices</h2></div><span className="subtle-label">YOUR COLLECTION</span></div>
    {batchId ? <div className="batch-tracking">
      <h3>Your image batch</h3><p>{jobs.length ? `${jobs.filter(job => !pending(job)).length} of ${jobs.length} outputs finished` : 'Checking your submission...'}</p>
      <p className="field-help">Each output has its own result. Select one to compare, download or add a completed image to your shop.</p>
      <div className="batch-jobs">{jobs.map(job => <button type="button" className="batch-job" key={job.id} onClick={() => callbacks.current.onSelect(job)}><span><strong>{job.filename}</strong><small>{outputName(job.preferences)}</small></span><span className={`batch-status ${job.status}`}>{LABELS[job.status]}</span></button>)}</div>
      {jobs.some(job => job.status === 'mock_completed') && <p className="prototype-note">Mock previews process your brief without generating images. They cannot be downloaded or added to your catalog.</p>}
      {(trackingError || error) && <p className="error-message" role="alert">{trackingError || error}</p>}
      <div className="suite-actions"><button type="button" className="secondary-button" disabled={submitting} onClick={() => { setError(''); setRecheck(value => value + 1) }}>Check submission / status</button>
        {uncertain && photos.length > 0 && <button type="button" className="primary-button" disabled={submitting} onClick={() => void submitBatch()}>{submitting ? 'Uploading...' : 'Retry this upload safely'}</button>}
        {uncertain && <button type="button" className="text-button" disabled={submitting} onClick={() => void cancelIncomplete()}>Cancel incomplete upload</button>}
        {!uncertain && jobs.length > 0 && !jobs.some(pending) && <button type="button" className="primary-button" onClick={() => { restored.current = true; setBatchId(''); setJobs([]); setError(''); setTrackingError(''); clearPhotos(); changed() }}>Create another batch</button>}</div>
      {uncertain && !photos.length && <p className="field-help">The original upload was interrupted and the selected files are no longer in this tab. Check its status or cancel this incomplete upload to release reserved credits, then select the photos again.</p>}
    </div> : <>
      <div className="bulk-dropzone" onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); addPhotos(Array.from(event.dataTransfer.files)) }}>
        <span className="eyebrow">ONE PHOTO OR A WHOLE SELECTION</span><h3>Start with your jewellery photos.</h3><p>Pick up to 10 photos, then set the direction for each. You can request several styles from the same upload.</p>
        <button type="button" className="secondary-button" disabled={frozen} onClick={() => input.current?.click()}>{photos.length ? 'Add more photos' : 'Choose photos'}</button>
        <input ref={input} type="file" hidden multiple accept="image/jpeg,image/png,image/webp" aria-label="Upload multiple jewellery photos" onChange={event => { addPhotos(Array.from(event.target.files || [])); event.target.value = '' }} />
        <small>JPG, PNG or WebP · 10 MB per photo · 50 MB total</small>
      </div>
      {photos.length > 0 && <>
        <nav className="bulk-photo-list" aria-label="Photos in this batch">{photos.map((item, index) => <button key={item.id} type="button" disabled={frozen} className={index === photoIndex ? 'selected' : ''} aria-current={index === photoIndex ? 'step' : undefined} onClick={() => { setReviewing(false); choosePhoto(index) }}><img src={item.url} alt="" /><span>Photo {index + 1}<small>{item.reviewed ? 'Answers saved' : 'Needs answers'}</small></span></button>)}</nav>
        {!reviewing && photo && <div className="bulk-questions">
          <div className="bulk-photo-heading"><div><p className="eyebrow">PHOTO {photoIndex + 1} OF {photos.length}</p><h3 tabIndex={-1} ref={heading}>{photo.file.name}</h3></div><button type="button" className="text-button" disabled={frozen} onClick={() => {
            URL.revokeObjectURL(photo.url); urls.current.delete(photo.url); changed()
            const next = photos.filter(item => item.id !== photo.id)
            setPhotos(next); const index = Math.min(photoIndex, Math.max(0, next.length - 1)); setPhotoIndex(index)
            setOutputId((Object.keys(next[index]?.outputs || {})[0] || 'product') as OutputId)
          }}>Remove photo</button></div>
          <img className="bulk-source-image" src={photo.url} alt={`Original for ${photo.file.name}`} />
          <fieldset disabled={frozen} className="bulk-output-picker"><legend>1. Which images would you like from this photo?</legend><p>Choose one or more. Each selected type creates a separate image.</p><div>{OUTPUTS.map(output => <label key={output.id} className={photo.outputs[output.id] ? 'selected' : ''}><input type="checkbox" checked={!!photo.outputs[output.id]} onChange={event => {
            const enabled = event.target.checked
            const outputs = { ...photo.outputs }
            if (enabled) outputs[output.id] = { ...DEFAULT_PREFERENCES, model_type: output.model, ...(output.id === 'closeup' ? { shot_type: 'Close-up' as const } : {}) }
            else delete outputs[output.id]
            setOutputId(enabled ? output.id : (Object.keys(outputs)[0] || 'product') as OutputId)
            updatePhoto(item => ({ ...item, outputs }))
          }} /><span><strong>{output.title}</strong><small>{output.description}</small></span></label>)}</div></fieldset>
          {Object.keys(photo.outputs).length > 0 && <div className="bulk-style-tabs" role="group" aria-label="Preferences for each selected output">{OUTPUTS.filter(output => photo.outputs[output.id]).map(output => <button key={output.id} type="button" disabled={frozen} aria-pressed={outputId === output.id} className={outputId === output.id ? 'selected' : ''} onClick={() => setOutputId(output.id)}>{output.title}</button>)}</div>}
          {preferences && <fieldset className="bulk-guided-fields" disabled={frozen}><legend className="sr-only">Guided answers for {outputName(preferences)}</legend>
            <p className="field-help">Guided answers for <strong>{outputName(preferences)}</strong>. Model questions are not applicable to product photos and close-ups.</p>
            <SelectField label="2. What age should the model appear?" value={preferences.age_range} options={['20-25', '25-30', '30-35', '35-40', '40-45', '45-50', '50-55', '55-60', '60+']} disabled={preferences.model_type === 'Product only'} onChange={value => updatePreference('age_range', value)} />
            <SelectField label="3. Which skin tone do you prefer?" value={preferences.skin_tone} options={['Choose for me', 'Fair', 'Light-medium', 'Medium', 'Deep']} disabled={preferences.model_type === 'Product only'} onChange={value => updatePreference('skin_tone', value)} />
            <SelectField label="4. What outfit style do you prefer?" value={preferences.outfit} options={['Traditional', 'Modern', 'Formal']} disabled={preferences.model_type === 'Product only'} onChange={value => updatePreference('outfit', value)} />
            <SelectField label="5. Where will you use this image?" value={preferences.use_case || 'Product catalog'} options={['Product catalog', 'Instagram post', 'WhatsApp sharing']} onChange={value => updatePreference('use_case', value)} />
            <ExtraWishes value={preferences.notes || ''} modelType={preferences.model_type} disabled={frozen} onSave={value => updatePreference('notes', value)} />
          </fieldset>}
          <button type="button" className="secondary-button" disabled={frozen || !Object.keys(photo.outputs).length} onClick={() => {
            setPhotos(items => items.map(item => item.id === photo.id ? { ...item, reviewed: true } : item))
            if (photoIndex < photos.length - 1) choosePhoto(photoIndex + 1)
          }}>{photoIndex < photos.length - 1 ? 'Save answers & next photo' : 'Save answers for this photo'}</button>
        </div>}
        <p className="bulk-total"><strong>{photos.length} source {photos.length === 1 ? 'photo' : 'photos'} · {total} selected {total === 1 ? 'output' : 'outputs'}</strong><span>{generationMode === 'mock' ? 'Mock preview: no images are generated and no credits are used.' : `${total} credits if generated live: 1 credit per image. Failed outputs return their credit. Mock previews are free.`}</span></p>
        {wallet && <p className="field-help">{wallet.balance} credits available. <a href="/wallet">View wallet</a></p>}
        {walletError && <p className="field-help">{walletError} <button type="button" className="text-button" onClick={() => void refreshWallet()}>Check credits</button></p>}
        {reviewing ? <div className="review-card bulk-review" ref={review} tabIndex={-1}><h3>Review all photos & image types</h3><p>Only these selected outputs will be requested.</p>{photos.map(item => <details key={item.id} open={photos.length === 1}><summary><strong>{item.file.name}</strong> · {Object.values(item.outputs).map(value => outputName(value!)).join(', ')}</summary>{Object.entries(item.outputs).map(([id, value]) => <div className="bulk-review-output" key={id}><h4>{outputName(value!)}</h4><PreferenceSummary preferences={value!} /></div>)}</details>)}<div className="suite-actions"><button type="button" className="primary-button" disabled={frozen || (generationMode === 'real' && !!wallet && wallet.balance < total)} onClick={() => void submitBatch()}>{submitting ? 'Uploading photos...' : `Confirm & request ${total} ${total === 1 ? 'image' : 'images'}`}</button><button type="button" className="text-button" disabled={frozen} onClick={() => setReviewing(false)}>Back to editing</button></div>{generationMode === 'real' && wallet && wallet.balance < total && <p className="error-message">Choose fewer outputs or check your wallet. The batch needs {total} credits.</p>}</div>
          : <button type="button" className="primary-button" disabled={frozen || photos.some(item => !item.reviewed) || !total} onClick={() => setReviewing(true)}>Review {total} selected {total === 1 ? 'image' : 'images'}</button>}
        {photos.some(item => !item.reviewed) && <p className="field-help">Save the guided answers for every photo before reviewing the batch.</p>}
      </>}
      {error && <p role="alert" className="error-message">{error}</p>}
    </>}
  </section>
}
