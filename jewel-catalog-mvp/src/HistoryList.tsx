import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { createPortal } from 'react-dom'
import { apiFetch } from './api'
import { CREATION_STATUS, creationShot, creationSpecs, isPending, type SavedJob } from './generationTypes'

type Upload = { key: string; title: string; newest: number; jobs: SavedJob[] }
type Shown = { id: string; x: number; top: number; bottom: number; original: boolean }

// One card per uploaded photo: images from the same request share a batch ID. Older images without one stand alone.
export function groupByUpload(jobs: SavedJob[]): Upload[] {
  const uploads = new Map<string, Upload>()
  for (const job of jobs) {
    const key = job.batchId || job.id
    const upload = uploads.get(key) ?? { key, title: '', newest: 0, jobs: [] }
    upload.jobs.push(job)
    upload.newest = Math.max(upload.newest, job.createdAt)
    uploads.set(key, upload)
  }
  return [...uploads.values()]
    .map(upload => ({ ...upload, title: [...new Set(upload.jobs.map(job => job.preferences.jewellery_type || 'Jewellery'))].join(' & ') }))
    .sort((a, b) => b.newest - a.newest)
}

const when = (time: number) => new Date(time).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const PREVIEW_WIDTH = 200
const PREVIEW_HEIGHT = 232
const canHover = () => matchMedia('(hover: hover) and (pointer: fine)').matches

// Hover previews load on demand as signed-in blobs. Every object URL is revoked when the list closes.
function usePreviewImages() {
  const cache = useRef(new Map<string, string>())
  const loading = useRef(new Map<string, AbortController>())
  const [, setLoaded] = useState(0)
  useEffect(() => {
    const urls = cache.current
    const requests = loading.current
    return () => {
      requests.forEach(request => request.abort())
      requests.clear()
      urls.forEach(url => { if (url) URL.revokeObjectURL(url) })
      urls.clear()
    }
  }, [])
  function load(job: SavedJob) {
    if (cache.current.has(job.id) || loading.current.has(job.id)) return
    const request = new AbortController()
    loading.current.set(job.id, request)
    const path = '/jobs/' + encodeURIComponent(job.id) + (job.status === 'completed' ? '/result' : '/source')
    void apiFetch(path, { signal: request.signal }).then(async response => {
      if (!response.ok) throw new Error('Preview unavailable')
      const blob = await response.blob()
      if (!blob.type.startsWith('image/')) throw new Error('Invalid preview')
      return URL.createObjectURL(blob)
    }).catch(() => '').then(url => {
      if (request.signal.aborted) { if (url) URL.revokeObjectURL(url); return }
      loading.current.delete(job.id)
      // An empty string marks a preview that could not load; nothing is shown for it.
      cache.current.set(job.id, url)
      setLoaded(count => count + 1)
    })
  }
  return { load, url: (id: string) => cache.current.get(id) }
}

function place(shown: Shown): CSSProperties {
  const left = Math.min(Math.max(shown.x - PREVIEW_WIDTH / 2, 8), innerWidth - PREVIEW_WIDTH - 8)
  const above = shown.top - PREVIEW_HEIGHT - 8
  const top = above >= 8 ? above : Math.min(shown.bottom + 8, innerHeight - PREVIEW_HEIGHT - 8)
  return { left, top }
}

export function HistoryList({ jobs, failedView, onOpen }: {
  jobs: SavedJob[]; failedView: boolean; onOpen: (job: SavedJob, button: HTMLButtonElement) => void
}) {
  const images = usePreviewImages()
  const [shown, setShown] = useState<Shown | null>(null)
  const showTimer = useRef(0)
  const hideTimer = useRef(0)

  useEffect(() => () => { clearTimeout(showTimer.current); clearTimeout(hideTimer.current) }, [])
  useEffect(() => {
    if (!shown) return
    const hide = () => setShown(null)
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') hide() }
    window.addEventListener('scroll', hide, { capture: true, passive: true })
    window.addEventListener('resize', hide)
    document.addEventListener('keydown', escape)
    return () => {
      window.removeEventListener('scroll', hide, { capture: true })
      window.removeEventListener('resize', hide)
      document.removeEventListener('keydown', escape)
    }
  }, [shown])

  // A short pause before showing, so moving the pointer across the list does not load every image.
  function schedule(job: SavedJob, row: HTMLElement, x?: number) {
    clearTimeout(hideTimer.current)
    clearTimeout(showTimer.current)
    if (isPending(job.status) || !canHover()) return
    showTimer.current = window.setTimeout(() => {
      if (!row.isConnected) return
      images.load(job)
      const rect = row.getBoundingClientRect()
      setShown({ id: job.id, x: x ?? rect.left + PREVIEW_WIDTH / 2 + 16, top: rect.top, bottom: rect.bottom, original: job.status !== 'completed' })
    }, 250)
  }
  function leave() {
    clearTimeout(showTimer.current)
    hideTimer.current = window.setTimeout(() => setShown(null), 120)
  }

  const previewUrl = shown && images.url(shown.id)
  return <>
    <div className="history-list">{groupByUpload(jobs).map(upload => {
      const headingId = 'upload-' + upload.key.replace(/[^A-Za-z0-9_-]/g, '')
      const count = upload.jobs.length
      return <section className="history-group" key={upload.key} aria-labelledby={headingId}>
        <div className="history-group-head">
          <h2 id={headingId}>{upload.title}</h2>
          <p>{[upload.newest > 0 ? when(upload.newest) : '', `${count} image${count === 1 ? '' : 's'}`].filter(Boolean).join(' · ')}</p>
        </div>
        <ul className="history-shots">{upload.jobs.map(job => {
          const details = failedView ? [job.message || 'This image could not be created.'] : creationSpecs(job.preferences)
          return <li key={job.id}>
            <button type="button" className="history-item" aria-haspopup="dialog"
              onPointerEnter={event => { if (event.pointerType !== 'touch') schedule(job, event.currentTarget, event.clientX) }}
              onPointerLeave={leave}
              onFocus={event => { if (event.currentTarget.matches(':focus-visible')) schedule(job, event.currentTarget) }}
              onBlur={leave}
              onClick={event => { clearTimeout(showTimer.current); setShown(null); onOpen(job, event.currentTarget) }}>
              <span><strong>{creationShot(job.preferences)}</strong>{details.length > 0 && <small>{details.join(' · ')}</small>}</span>
              <span className="history-status">{CREATION_STATUS[job.status]}</span>
            </button>
          </li>
        })}</ul>
      </section>
    })}</div>
    {shown && previewUrl !== '' && createPortal(
      <div className="history-hover-preview" aria-hidden="true" style={place(shown)}
        onPointerEnter={() => clearTimeout(hideTimer.current)} onPointerLeave={leave}>
        {previewUrl ? <img src={previewUrl} alt="" /> : <span className="history-hover-loading" />}
        {shown.original && <small>Original photo</small>}
      </div>, document.body)}
  </>
}
