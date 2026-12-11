import { useEffect, useRef, useState, type MouseEvent } from 'react'
import { AddToShop } from './AddToShop'
import { useAuth } from './AuthContext'
import { PreferenceSummary } from './GenerationQuestions'
import { apiFetch } from './api'
import { CREATION_STATUS, creationDownloadName, creationSpecs, creationTitle, isPending, type JobStatus, type SavedJob } from './generationTypes'

export type CreationProgress = Pick<SavedJob, 'status' | 'message' | 'retryAfter'>

function PrivateImage({ path, alt }: { path: string; alt: string }) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    let objectUrl = ''
    void apiFetch(path, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Image unavailable')
      const blob = await response.blob()
      if (!blob.type.startsWith('image/')) throw new Error('Invalid image response')
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob)
      setUrl(objectUrl)
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true)
    })
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [path, retry])
  if (failed) return <div className="creation-image-error" role="alert">
    <p>This image could not be loaded.</p>
    <button type="button" className="text-button" onClick={() => { setFailed(false); setUrl(''); setRetry(value => value + 1) }}>Try again</button>
  </div>
  return url ? <img src={url} alt={alt} onError={() => setFailed(true)} /> : <p role="status">Loading photo…</p>
}

function onBackdrop(event: MouseEvent<HTMLDialogElement>) {
  if (event.target !== event.currentTarget) return false
  const bounds = event.currentTarget.getBoundingClientRect()
  return event.clientX < bounds.left || event.clientX >= bounds.right
    || event.clientY < bounds.top || event.clientY >= bounds.bottom
}

export function CreationPreview({ job, onStatus, onDelete, onClose }: {
  job: SavedJob
  onStatus: (id: string, progress: CreationProgress) => void
  onDelete: (id: string) => void
  onClose: () => void
}) {
  const { refreshWallet, account } = useAuth()
  const dialog = useRef<HTMLDialogElement>(null)
  const pressedBackdrop = useRef(false)
  const downloadRequest = useRef<AbortController | null>(null)
  const [progress, setProgress] = useState<CreationProgress>(job)
  const [showOriginal, setShowOriginal] = useState(false)
  const [showCatalog, setShowCatalog] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [trackingError, setTrackingError] = useState('')
  const [actionError, setActionError] = useState('')
  const [missing, setMissing] = useState(false)
  const [recheck, setRecheck] = useState(0)
  const basePath = '/jobs/' + encodeURIComponent(job.id)
  const pending = isPending(progress.status)
  const completed = progress.status === 'completed'
  const details = creationSpecs(job.preferences)
  if (job.createdAt > 0) details.push(new Date(job.createdAt).toLocaleDateString())

  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => { element?.close(); downloadRequest.current?.abort() }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    let disposed = false
    const started = Date.now()
    setTrackingError('')
    async function poll() {
      const timeout = setTimeout(() => {
        if (!disposed) setTrackingError('Status check timed out. Try again without submitting another request.')
        controller.abort()
      }, 20_000)
      try {
        const response = await apiFetch(basePath, { signal: controller.signal })
        if (!response.ok) {
          if (response.status === 404 && !disposed) setMissing(true)
          throw new Error(response.status === 404 ? 'This creation is no longer available.' : 'Status is unavailable. Please try again.')
        }
        const value: { status: JobStatus; message?: string; retry_after?: number } = await response.json()
        if (disposed || controller.signal.aborted) return
        if (!Object.hasOwn(CREATION_STATUS, value.status)) throw new Error('The creation status could not be read. Please try again.')
        setMissing(false)
        const next = { status: value.status, message: value.message, retryAfter: value.retry_after }
        setProgress(next)
        onStatus(job.id, next)
        if (isPending(value.status)) timer = setTimeout(poll, Date.now() - started > 180_000 ? 10_000 : 2000)
        else if (isPending(job.status)) void refreshWallet()
      } catch (error) {
        if (!disposed && !controller.signal.aborted) setTrackingError(
          error instanceof Error && error.message !== 'Failed to fetch' ? error.message : 'Connection lost. Check your connection and try again.',
        )
      } finally { clearTimeout(timeout) }
    }
    void poll()
    return () => { disposed = true; controller.abort(); clearTimeout(timer) }
  }, [basePath, job.id, job.status, onStatus, recheck, refreshWallet])

  async function removeCreation() {
    if (deleting || pending) return
    setDeleting(true)
    setActionError('')
    try {
      const response = await apiFetch(basePath, { method: 'DELETE' })
      if (!response.ok && response.status !== 404) throw new Error()
      onDelete(job.id)
    } catch {
      setActionError('This creation could not be deleted. Please try again.')
      setDeleting(false)
    }
  }

  async function download() {
    if (!completed || missing || downloadRequest.current) return
    const request = new AbortController()
    downloadRequest.current = request
    setDownloading(true)
    setActionError('')
    try {
      const response = await apiFetch(basePath + '/result', { signal: request.signal })
      if (!response.ok) throw new Error()
      const blob = await response.blob()
      if (request.signal.aborted) return
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = creationDownloadName(job)
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch {
      if (!request.signal.aborted) setActionError('The image could not be downloaded. Check your connection and try again.')
    } finally {
      downloadRequest.current = null
      if (!request.signal.aborted) setDownloading(false)
    }
  }

  return <>
    <dialog ref={dialog} className="history-preview-dialog creation-preview" aria-labelledby="creation-preview-title"
      onPointerDown={event => { pressedBackdrop.current = event.button === 0 && onBackdrop(event) }}
      onPointerCancel={() => { pressedBackdrop.current = false }}
      onClick={event => {
        if (!deleting && pressedBackdrop.current && onBackdrop(event)) event.currentTarget.close()
        pressedBackdrop.current = false
      }}
      onCancel={event => { if (deleting) event.preventDefault() }}
      onClose={event => { if (!event.currentTarget.open) onClose() }}>
      <header className="creation-preview-header">
        <div><h2 id="creation-preview-title">{creationTitle(job.preferences)}</h2>
          <p className="creation-preview-status" role="status">{pending && !trackingError && <span className="spinner" />}{missing ? 'Unavailable' : CREATION_STATUS[progress.status]}
            {details.length > 0 && <span> · {details.join(' · ')}</span>}</p></div>
        <button type="button" className="profile-close" aria-label="Close preview" autoFocus disabled={deleting} onClick={() => dialog.current?.close()}>&times;</button>
      </header>
      {trackingError && <div className="tracking-notice" role="alert"><p>{trackingError}</p>{!missing && <button type="button" className="text-button" onClick={() => setRecheck(value => value + 1)}>Check status again</button>}</div>}
      {progress.message && !missing && <p className="tracking-notice">{progress.message}{!!progress.retryAfter && ` Next retry in about ${progress.retryAfter} seconds.`}</p>}
      {!completed && !missing && <p>{progress.status === 'mock_completed' ? 'Your brief was saved. No image was created.'
        : progress.status === 'failed' ? 'You can review your choices and try again.' : 'You can close this preview while your image is being created.'}</p>}
      {!missing && (completed || showOriginal) && <div className={completed && showOriginal ? 'history-preview-images' : 'history-preview-images creation-image-single'}>
        {completed && <figure><figcaption>Created image</figcaption><PrivateImage path={basePath + '/result'} alt="Created jewellery image" /></figure>}
        {showOriginal && <figure><figcaption>Original photo</figcaption><PrivateImage path={basePath + '/source'} alt="Original jewellery photo" /></figure>}
      </div>}
      {!missing && <div className="history-preview-actions">
        {completed && <button type="button" className="primary-button" disabled={downloading || deleting} onClick={() => void download()}>{downloading ? 'Downloading…' : 'Download PNG'}</button>}
        <button type="button" className="secondary-button" disabled={deleting} aria-expanded={showOriginal} onClick={() => setShowOriginal(value => !value)}>{showOriginal ? 'Hide original' : completed ? 'Compare with original' : 'View original'}</button>
        {account?.catalog_access && completed && <button type="button" className="secondary-button" disabled={deleting} onClick={() => setShowCatalog(true)}>Add to catalog</button>}
        {progress.status === 'failed' && job.batchId && job.preferences.shot_style && <a className="secondary-button" href={'/studio?request=' + encodeURIComponent(job.batchId)}>Reopen photo and style choices</a>}
      </div>}
      {actionError && <p role="alert" className="error-message">{actionError}</p>}
      {!missing && <details className="request-details"><summary>Creation details</summary><PreferenceSummary preferences={job.preferences} /><p>Request ID <code>{job.id}</code></p></details>}
      {!missing && !pending && <div className="delete-request">
        {confirmDelete ? <><p>Delete this creation and its photos?</p><button type="button" className="secondary-button" disabled={deleting} onClick={() => void removeCreation()}>{deleting ? 'Deleting…' : 'Confirm deletion'}</button><button type="button" className="text-button" disabled={deleting} onClick={() => { setConfirmDelete(false); setActionError('') }}>Keep creation</button></>
          : <button type="button" className="text-button" onClick={() => { setConfirmDelete(true); setActionError('') }}>Delete creation</button>}
      </div>}
    </dialog>
    {account?.catalog_access && showCatalog && <AddToShop job={job} onClose={() => setShowCatalog(false)}>
      <PrivateImage path={basePath + '/result'} alt="Finished jewellery image to add to the shop" />
    </AddToShop>}
  </>
}
