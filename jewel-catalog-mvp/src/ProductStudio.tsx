import { useEffect, useRef, useState } from 'react'
import { apiFetch } from './api'
import { useAuth } from './AuthContext'
import { ExtraWishes, PreferenceSummary } from './GenerationQuestions'
import { DEFAULT_PREFERENCES, WHITE_BACKGROUND_SHOT, applicableWishes, creationSpecs, creationTitle, type Preferences, type SavedJob, type JobStatus } from './generationTypes'

import { DirectionTiles, ProductTiles, ShotTiles, backgrounds, skinTones, worn } from './StudioTiles'

const sharedDefaults: Preferences = {
  ...DEFAULT_PREFERENCES, model_type: 'Female', export_preset: 'Catalogue', background: 'Luxury studio', age_range: '20-30', skin_tone: 'Medium', use_case: undefined,
}
type BatchResponse = { batch_id: string; upload_complete: boolean; jobs: { job_id: string; batch_id: string; filename: string; created_at: string; status: JobStatus; message?: string; retry_after?: number; preferences: Partial<Preferences> }[] }
const LABELS: Record<JobStatus, string> = { received: 'Queued', queued: 'Queued', processing: 'Creating image', completed: 'Ready', mock_completed: 'Preview complete', failed: 'Failed' }
const pending = (job: SavedJob) => ['received', 'queued', 'processing'].includes(job.status)
function savedJobs(data: BatchResponse): SavedJob[] {
  if (!data.jobs?.length || data.jobs.some(job => !/^[\da-f-]{36}$/i.test(job.job_id) || !Object.hasOwn(LABELS, job.status))) throw new Error('The batch response could not be read. Check its status before retrying.')
  return data.jobs.map(job => ({ id: job.job_id, batchId: data.batch_id, filename: job.filename,
    createdAt: Date.parse(job.created_at), status: job.status, message: job.message, retryAfter: job.retry_after,
    preferences: { ...DEFAULT_PREFERENCES, ...job.preferences, use_case: job.preferences.use_case } }))
}

export function ProductStudio(props: {
  initialBatchId?: string; deletedJobIds: ReadonlySet<string>
  onSelect: (job: SavedJob, button: HTMLButtonElement) => void
}) {
  const { generationMode, creativeWishesAvailable, whiteBackgroundAvailable, wallet, walletError, refreshWallet } = useAuth()
  const [file, setFile] = useState<File | null>(null)
  const confirmedBatch = useRef('')
  const [category, setCategory] = useState('')
  const [selectedShots, setSelectedShots] = useState<string[] | null>(null)
  const defaultShot = whiteBackgroundAvailable ? WHITE_BACKGROUND_SHOT : 'Studio'
  const selected = selectedShots ?? [defaultShot]
  const [shared, setShared] = useState<Preferences>(sharedDefaults)
  const [overrides, setOverrides] = useState<Record<string, Partial<Preferences>>>({})
  const [editing, setEditing] = useState('')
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
  const controller = useRef<AbortController | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const review = useRef<HTMLDivElement>(null)
  const total = selected.length
  const frozen = submitting || uncertain
  const imageCount = `${total} ${total === 1 ? 'image' : 'images'}`
  const creditCount = `${total} ${total === 1 ? 'credit' : 'credits'}`
  const shotSummaries = {
    real: `You’ll create ${imageCount} for ${creditCount}.`,
    mock: `${total} ${total === 1 ? 'shot' : 'shots'} selected · Free preview`,
    loading: 'Checking credit cost…',
  }
  const shotSummary = total ? shotSummaries[generationMode ?? 'loading'] : 'Pick a shot to see your total.'
  function choices(style: string): Preferences {
    const prefs = { ...shared, ...overrides[style], jewellery_type: category, shot_style: style }
    const model = worn(style)
    return { ...prefs, model_type: model ? prefs.model_type : 'Product only',
      wish_presets: applicableWishes(prefs.wish_presets ?? [], model).map(([id]) => id) }
  }
  const currentStyle = total === 1 ? selected[0] : editing
  const currentValues = currentStyle ? choices(currentStyle) : shared
  const showModel = currentStyle ? worn(currentStyle) : selected.some(worn)
  const allowModelWishes = currentStyle ? worn(currentStyle) : total > 0 && selected.every(worn)
  const choosesLook = creativeWishesAvailable && (currentStyle ? currentValues.creative_direction === 'surprise'
    : total > 0 && selected.every(style => choices(style).creative_direction === 'surprise'))
  const whiteBackground = currentStyle === WHITE_BACKGROUND_SHOT
  function choosePresentation(type: Preferences['model_type']) {
    changed()
    const wantsModel = type !== 'Product only'
    const matching = selected.find(style => worn(style) === wantsModel)
    const target = (currentStyle && worn(currentStyle) === wantsModel ? currentStyle : matching)
      || (wantsModel ? 'Modern Wear' : defaultShot)
    if (!selected.includes(target)) {
      setSelectedShots(currentStyle ? selected.map(style => style === currentStyle ? target : style) : [...selected, target])
      if (currentStyle) setOverrides(current => ({ ...current, [target]: current[currentStyle] ?? {} }))
    }
    setEditing(target)
    if (wantsModel) {
      if (!currentStyle) {
        updateDirection({ model_type: type })
      } else {
        setOverrides(current => ({ ...current, [target]: { ...current[target], model_type: type } }))
      }
    }
  }
  function updateDirection(patch: Partial<Preferences>) {
    changed()
    if (editing && total > 1) {
      setOverrides(current => ({ ...current, [editing]: { ...current[editing], ...patch } }))
      return
    }
    setShared(current => ({ ...current, ...patch }))
    setOverrides(current => Object.fromEntries(Object.entries(current).map(([style, values]) => [
      style, Object.fromEntries(Object.entries(values).filter(([key]) => !(key in patch))),
    ])))
  }
  useEffect(() => () => controller.current?.abort(), [])
  useEffect(() => { if (reviewing) review.current?.focus() }, [reviewing])
  useEffect(() => {
    if (props.initialBatchId && !restored.current && !file && !batchId) {
      restored.current = true
      setBatchId(props.initialBatchId)
    }
  }, [props.initialBatchId, file, batchId])

  useEffect(() => {
    if (!batchId) return
    const abort = new AbortController()
    let stopped = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const deadline = Date.now() + 180_000
    setTrackingError('')
    async function poll() {
      const timeout = setTimeout(() => {
        if (!stopped) setTrackingError('Status check timed out. Your batch is saved; check again without uploading twice.')
        abort.abort()
      }, 20_000)
      try {
        const response = await apiFetch('/batches/' + batchId, { signal: abort.signal })
        if (!response.ok) throw new Error(response.status === 404 ? 'This batch is not confirmed yet. Retry the same upload safely, or check again.' : 'Batch status is unavailable. Check again without creating a duplicate batch.')
        const data = await response.json() as BatchResponse
        if (stopped) return
        const latest = savedJobs(data)
        setJobs(latest)
        if (!data.upload_complete) {
          setUncertain(true)
          setTrackingError('The photos have not all reached the server. Retry the same upload to finish it safely.')
          return
        }
        setUncertain(false)
        const newlyConfirmed = confirmedBatch.current !== data.batch_id
        confirmedBatch.current = data.batch_id
        if (latest.some(pending)) {
          if (newlyConfirmed) void refreshWallet()
          timer = setTimeout(poll, Date.now() > deadline ? 10_000 : 2500)
        } else void refreshWallet()
      } catch (reason) {
        if (!stopped && !abort.signal.aborted) setTrackingError(reason instanceof Error ? reason.message : 'Check the batch status again.')
      } finally { clearTimeout(timeout) }
    }
    void poll()
    return () => { stopped = true; abort.abort(); clearTimeout(timer) }
  }, [batchId, recheck, refreshWallet])

  function changed() {
    restored.current = true
    key.current = crypto.randomUUID()
    setReviewing(false)
    setError('')
  }
  function chooseFile(files: File[]) {
    if (frozen || !files.length) return
    if (files.length !== 1) { setError('Choose one product photo.'); return }
    const item = files[0]
    if (!['image/png', 'image/jpeg'].includes(item.type) || !item.size || item.size > 5 * 1024 * 1024) {
      setError('Choose a nonempty JPG or PNG up to 5 MB.')
      return
    }
    changed()
    setFile(item)
  }
  async function editAgain() {
    if (lock.current) return
    let restoreError = ''
    if (!file && jobs.length) {
      lock.current = true
      setSubmitting(true)
      try {
        const original = jobs.find(job => !props.deletedJobIds.has(job.id))
        if (!original) throw new Error()
        const response = await apiFetch('/jobs/' + original.id + '/source')
        if (!response.ok) throw new Error()
        setFile(new File([await response.blob()], original.filename, { type: 'image/png' }))
      } catch {
        restoreError = 'Choose the original photo again. Your shot choices have been restored.'
      } finally {
        lock.current = false
        setSubmitting(false)
      }
    }
    if (!file && jobs.every(job => job.preferences.shot_style)) {
      setSelectedShots(jobs.map(job => job.preferences.shot_style!))
      setCategory(jobs[0].preferences.jewellery_type === 'Pendant' ? '' : jobs[0].preferences.jewellery_type || '')
      setOverrides(Object.fromEntries(jobs.map(job => {
        const { export_preset, model_type, outfit, notes, wish_presets, creative_direction } = job.preferences
        const previous = job.preferences
        const skin_tone = skinTones.includes(previous.skin_tone) ? previous.skin_tone : sharedDefaults.skin_tone
        const age = parseInt(previous.age_range, 10)
        const age_range = age >= 50 || previous.age_range === 'Mature adult' ? '50+' : age >= 40 ? '40-50' : age >= 30 ? '30-40' : '20-30'
        const background = backgrounds.includes(previous.background || '') ? previous.background : sharedDefaults.background
        return [job.preferences.shot_style!, { export_preset, background, model_type, age_range, skin_tone, outfit, notes, wish_presets, creative_direction }]
      })))
    }
    setBatchId('')
    setJobs([])
    setEditing('')
    setTrackingError('')
    if (file) setFile(new File([file], file.name, { type: file.type }))
    changed()
    setError(restoreError)
  }
  async function submitBatch() {
    if (lock.current || !file || !generationMode || !category || !total) return
    lock.current = true; setSubmitting(true); setError('')
    const abort = new AbortController()
    controller.current = abort
    const timeout = setTimeout(() => abort.abort(), 120_000)
    let ambiguous = true
    try {
      const body = new FormData()
      if (generationMode) body.append('expected_mode', generationMode)
      body.append('images', file)
      const outputs = selected.map(style => {
        const values = choices(style)
        const { jewellery_type, shot_style, export_preset, background, model_type, notes, wish_presets, creative_direction } = values
        const base = { jewellery_type, shot_style, export_preset, background, model_type, notes: notes || '' }
        const wishes = creativeWishesAvailable ? { wish_presets, creative_direction } : {}
        return worn(style) ? { ...base, ...wishes, age_range: values.age_range, skin_tone: values.skin_tone, outfit: values.outfit } : { ...base, ...wishes }
      })
      body.append('brief', JSON.stringify({ photos: [{ outputs }] }))
      const response = await apiFetch('/batches', { method: 'POST', headers: { 'Idempotency-Key': key.current }, body, signal: abort.signal })
      if (!response.ok) {
        ambiguous = response.status >= 500 || response.status === 409
        const failure = await response.json().catch(() => null)
        throw new Error(failure?.detail || 'The batch could not be accepted. Check its status before retrying.')
      }
      const data = await response.json() as BatchResponse
      const accepted = savedJobs(data)
      setJobs(accepted); setBatchId(data.batch_id); setUncertain(!data.upload_complete); setReviewing(false)
      if (data.upload_complete) confirmedBatch.current = data.batch_id
      void refreshWallet()
      restored.current = true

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
      void refreshWallet()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Check the batch status again.') }
    finally { lock.current = false; setSubmitting(false) }
  }

  const visibleJobs = jobs.filter(job => !props.deletedJobIds.has(job.id))
  return <section className="panel product-studio" aria-label="Product photography">
    {batchId ? <div className="batch-tracking">
      <h2>Your image request</h2><p>{visibleJobs.length ? `${visibleJobs.filter(job => !pending(job)).length} of ${visibleJobs.length} outputs finished` : jobs.length ? 'All creations from this request were deleted.' : 'Checking your submission...'}</p>
      {visibleJobs.length > 0 && <p className="field-help">Select a creation to preview it.</p>}
      {jobs.some(pending) && <p className="tracking-notice" role="status">Your requests are saved and processed in the background. Busy image services are retried automatically; you can return later without uploading again.</p>}
      <div className="batch-jobs">{visibleJobs.map(job => {
        const details = creationSpecs(job.preferences)
        return <button type="button" className="batch-job" key={job.id} aria-haspopup="dialog" onClick={event => props.onSelect(job, event.currentTarget)}>
          <span><strong>{creationTitle(job.preferences)}</strong>
            {details.length > 0 && <small>{details.join(' · ')}</small>}
            {job.message && <small>{job.message}{!!job.retryAfter && ` Next retry in about ${job.retryAfter} seconds.`}</small>}
          </span>
          <span className={`batch-status ${job.status}`}>{LABELS[job.status]}</span>
        </button>
      })}</div>
      {(trackingError || error) && <p className="error-message" role="alert">{trackingError || error}</p>}
      <div className="suite-actions"><button type="button" className="secondary-button" disabled={submitting} onClick={() => { setError(''); setRecheck(value => value + 1) }}>Check submission / status</button>
        {uncertain && file && <button type="button" className="primary-button" disabled={submitting} onClick={() => void submitBatch()}>{submitting ? 'Uploading...' : 'Retry this upload safely'}</button>}
        {uncertain && <button type="button" className="text-button" disabled={submitting} onClick={() => void cancelIncomplete()}>Cancel incomplete upload</button>}
        {!uncertain && jobs.length > 0 && !jobs.some(pending) && <button type="button" className="primary-button" disabled={submitting} onClick={() => void editAgain()}>Edit photo & choices</button>}</div>
      {uncertain && !file && <p className="field-help">The original upload was interrupted and the selected files are no longer in this tab. Check its status or cancel this incomplete upload to release reserved credits, then select the photos again.</p>}
    </div> : <>
      <h2 className="product-upload-heading"><span className="generation-step">01</span>Upload your photo</h2>
      <div className="product-upload" onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); chooseFile(Array.from(event.dataTransfer.files)) }}>
        <p>{file?.name || 'One clear photo of the whole piece. JPG or PNG, up to 5 MB.'}</p>
        <button type="button" className="secondary-button" disabled={frozen} onClick={() => input.current?.click()}>{file ? 'Replace photo' : 'Choose photo'}</button>
        <input ref={input} type="file" hidden accept="image/jpeg,image/png" aria-label="Upload product photo" onChange={event => { chooseFile(Array.from(event.target.files || [])); event.target.value = '' }} />
      </div>
      {reviewing ? <div className="review-card" ref={review} tabIndex={-1}>
        <h2><span className="generation-step">05</span>Review & create</h2><p>{file?.name} · {category}</p>
        {selected.map(style => {
          const prefs = choices(style)
          return <details key={style} open={total === 1}><summary>{style} · {prefs.export_preset}{prefs.creative_direction === 'surprise' && ' · Surprise me'}</summary><PreferenceSummary preferences={prefs} /></details>
        })}
        {generationMode === 'real' && <p className="studio-quote">{imageCount} · {creditCount}</p>}
        <p>We’ll check the piece before creating your images. If the photo is unclear, we’ll explain how to fix it. You spend 0 credits on that request.</p>
        <div className="suite-actions"><button type="button" className="primary-button" disabled={frozen || !generationMode || (generationMode === 'real' && !!wallet && wallet.balance < total)} onClick={() => void submitBatch()}>{submitting ? 'Submitting…' : 'Confirm & create'}</button>
        <button type="button" className="text-button" disabled={frozen} onClick={() => setReviewing(false)}>Back to editing</button></div>
      </div> : <>
        <ProductTiles value={category} select={value => { changed(); setCategory(value) }} />
        <ShotTiles selected={selected} summary={shotSummary} whiteBackgroundAvailable={whiteBackgroundAvailable} availableCredits={generationMode === 'real' ? wallet?.balance : undefined} toggle={style => {
          changed()
          setSelectedShots(selected.includes(style) ? selected.filter(value => value !== style) : [...selected, style])
          if (editing === style || (selected.includes(style) && selected.length <= 2)) setEditing('')
        }} />
        <section className="generation-styling" aria-labelledby="generation-styling-title">
          <h2 id="generation-styling-title"><span className="generation-step">04</span>Set the look</h2>
          {total > 1 && <div className="shot-directions" role="group" aria-labelledby="shot-directions-label">
            <span id="shot-directions-label">Apply settings to</span>
            <div>{['', ...selected].map(style =>
              <button key={style} type="button" aria-pressed={editing === style} onClick={() => setEditing(style)}>{style || 'All shots'}</button>)}</div>
          </div>}
          {choosesLook && <p className="field-help">Surprise me is on. Jewel Studio will choose the look for these shots.</p>}
          <DirectionTiles values={currentValues} model={showModel} choosesLook={choosesLook} fixedWhite={whiteBackground && !choosesLook} present={choosePresentation} patch={updateDirection} />
          <ExtraWishes preferences={currentValues} allowModelWishes={allowModelWishes} creativeAvailable={creativeWishesAvailable} whiteBackground={whiteBackground}
            disabled={frozen} onSave={updateDirection} />
        </section>
        <div className="generation-review-step"><h2><span className="generation-step">05</span>Review & create</h2>
        <button className="primary-button" type="button" disabled={!file || !category || !total || !generationMode} onClick={() => setReviewing(true)}>Review images</button>
        {(!file || !category || !total) && <p className="field-help">{!file ? 'Choose your product photo to continue.' : !category ? 'Choose the jewellery type to continue.' : 'Select at least one shot style.'}</p>}
        </div>
      </>}
      {!generationMode && <p role="status">Credit pricing is unavailable. <button type="button" className="text-button" onClick={() => window.location.reload()}>Reload studio</button></p>}
      {generationMode === 'real' && wallet && wallet.balance < total && <p role="status">This request needs {total} credits. Choose fewer shots or <a href="/wallet#buy-credits">see credit packs</a>.</p>}
      {walletError && <p className="field-help">{walletError} <button className="text-button" onClick={() => void refreshWallet()}>Check credits</button></p>}
      {error && <p role="alert" className="error-message">{error}</p>}
    </>}
  </section>
}
