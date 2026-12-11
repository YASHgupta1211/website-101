import { useCallback, useEffect, useRef, useState } from 'react'
import { useAuth } from './AuthContext'
import { CreationPreview, type CreationProgress } from './CreationPreview'
import { ProductStudio } from './ProductStudio'
import { SiteFooter, SiteHeader } from './SiteChrome'
import { apiFetch } from './api'
import { CREATION_STATUS, DEFAULT_PREFERENCES, creationSpecs, creationTitle, isPending, type JobStatus, type Preferences, type SavedJob } from './generationTypes'

function StudioMenu({ requests }: { requests: boolean }) {
  const menu = useRef<HTMLDialogElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const pressedBackdrop = useRef(false)

  return <>
    <button ref={trigger} className="studio-menu-trigger" type="button" aria-label="Studio menu" aria-haspopup="dialog" aria-controls="studio-menu" onClick={() => menu.current?.showModal()}>
      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
      <span>Studio menu</span>
    </button>
    <dialog ref={menu} id="studio-menu" className="studio-menu" aria-labelledby="studio-menu-title"
      onPointerDown={event => { pressedBackdrop.current = event.button === 0 && event.target === event.currentTarget && event.clientX >= event.currentTarget.getBoundingClientRect().right }}
      onPointerCancel={() => { pressedBackdrop.current = false }}
      onClick={event => {
        if (pressedBackdrop.current && event.target === event.currentTarget && event.clientX >= event.currentTarget.getBoundingClientRect().right) event.currentTarget.close()
        pressedBackdrop.current = false
      }}
      onClose={() => trigger.current?.focus({ preventScroll: true })}>
      <div className="studio-menu-heading"><h2 id="studio-menu-title">Studio menu</h2><button className="profile-close" type="button" aria-label="Close Studio menu" onClick={() => menu.current?.close()}>&times;</button></div>
      <nav aria-label="Image creation navigation" onClick={event => {
        const link = event.target instanceof Element ? event.target.closest('a') : null
        if (!link || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
        if (link.getAttribute('aria-current') === 'page') event.preventDefault()
        menu.current?.close()
      }}>
        <a className="studio-menu-link" href="/studio" aria-current={requests ? undefined : 'page'}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden="true"><path d="M12 3l2.3 6.7L21 12l-6.7 2.3L12 21l-2.3-6.7L3 12l6.7-2.3L12 3Z" /></svg>
          Create image
        </a>
        <a className="studio-menu-link" href="/studio/requests" aria-current={requests ? 'page' : undefined}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden="true"><path d="M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm-1 13 6-6 5 5 3-3 4 4M16 7h.01" /></svg>
          Recent creations
        </a>
      </nav>
    </dialog>
  </>
}

type JobRecord = {
  job_id: string; filename: string; created_at: string; status: JobStatus; batch_id?: string
  message?: string; retry_after?: number; preferences: Partial<Preferences>
}
type CreationsPage = { jobs: JobRecord[]; next_cursor: string | null }
const LEGACY_HISTORY_LIMIT = 100

function savedCreation(job: JobRecord): SavedJob {
  return {
    id: job.job_id, batchId: job.batch_id, filename: job.filename, createdAt: Date.parse(job.created_at) || 0,
    status: job.status, message: job.message, retryAfter: job.retry_after,
    preferences: { ...DEFAULT_PREFERENCES, ...job.preferences, use_case: job.preferences.use_case },
  }
}

export function StudioPage({ requests }: { requests: boolean }) {
  const { profile, user } = useAuth()
  const firstName = (profile?.name.trim() || user?.displayName?.trim())?.split(/\s+/)[0]
  const [history, setHistory] = useState<SavedJob[]>([])
  const [cursor, setCursor] = useState<string | null>(null)
  const [nextCursor, setNextCursor] = useState<string | null>(null)
  const [historyError, setHistoryError] = useState('')
  const [legacyHistory, setLegacyHistory] = useState(false)
  const [loading, setLoading] = useState(true)
  const [historyReload, setHistoryReload] = useState(0)
  const [preview, setPreview] = useState<SavedJob | null>(null)
  const [deletedIds, setDeletedIds] = useState<ReadonlySet<string>>(() => new Set())
  const opener = useRef<HTMLButtonElement | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const visibleHistory = history.filter(job => !deletedIds.has(job.id))

  useEffect(() => {
    const controller = new AbortController()
    const path = requests ? '/jobs/history' + (cursor ? '?cursor=' + encodeURIComponent(cursor) : '') : '/jobs'
    setLoading(true)
    setHistoryError('')
    void apiFetch(path, { signal: controller.signal }).then(async response => {
      const useLegacyHistory = requests && cursor === null && response.status === 404
      if (useLegacyHistory) {
        response = await apiFetch('/jobs?limit=' + LEGACY_HISTORY_LIMIT, { signal: controller.signal })
      }
      if (!response.ok) throw new Error('Creations unavailable')
      const data: JobRecord[] | CreationsPage = await response.json()
      if (controller.signal.aborted) return
      const jobs = (Array.isArray(data) ? data : data.jobs).map(savedCreation)
      setHistory(current => {
        if (!cursor) return jobs
        const shown = new Set(current.map(job => job.id))
        return [...current, ...jobs.filter(job => !shown.has(job.id))]
      })
      setNextCursor(Array.isArray(data) ? null : data.next_cursor)
      setLegacyHistory(useLegacyHistory)
    }).catch(() => {
      if (!controller.signal.aborted) setHistoryError(requests
        ? 'Your creations could not be loaded. Check your connection and try again.'
        : 'We could not check for an active creation. Try again to restore its status.')
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [cursor, historyReload, requests])

  function openPreview(job: SavedJob, button: HTMLButtonElement) {
    opener.current = button
    setPreview(job)
  }
  function closePreview() {
    setPreview(null)
    const button = opener.current
    opener.current = null
    requestAnimationFrame(() => (button?.isConnected ? button : heading.current)?.focus({ preventScroll: true }))
  }
  function deleteCreation(id: string) {
    setDeletedIds(current => new Set(current).add(id))
    closePreview()
  }
  const updateProgress = useCallback((id: string, progress: CreationProgress) => {
    setHistory(current => current.map(item => item.id === id ? { ...item, ...progress } : item))
  }, [])

  return <main className="app-shell">
    <SiteHeader />
    <div className={requests ? 'dashboard-content' : 'dashboard-content generation-workspace'}>
      <section className="workspace-intro" id="studio" aria-labelledby="studio-heading">
        {!requests && <p className="dashboard-greeting">{firstName ? `Hi, ${firstName}` : 'Hi'}</p>}
        <h1 ref={heading} tabIndex={-1} id="studio-heading" className={requests ? undefined : 'generate-image-title'}>{requests ? 'Recent creations' : 'Create your image'}</h1>
        <StudioMenu requests={requests} />
      </section>
      <section className="workspace product-workspace" aria-label={requests ? 'Saved creations' : 'Catalog generator'}>
        {requests ? <section className="panel history-panel" id="requests" aria-label="Creation history">
          {visibleHistory.length > 0 && <div className="history-list">{visibleHistory.map(job => {
            const details = creationSpecs(job.preferences)
            if (job.createdAt > 0) details.push(new Date(job.createdAt).toLocaleDateString())
            return <button type="button" className="history-item" key={job.id} aria-haspopup="dialog" onClick={event => openPreview(job, event.currentTarget)}>
              <span><strong>{creationTitle(job.preferences)}</strong>{details.length > 0 && <small>{details.join(' · ')}</small>}</span>
              <span className="history-status">{CREATION_STATUS[job.status]}</span>
            </button>
          })}</div>}
          {!loading && !historyError && !visibleHistory.length && <p className="history-empty">Your creations will appear here after you make your first image request.</p>}
          {loading && <p className="history-empty" role="status">Loading creations…</p>}
          {!loading && !historyError && nextCursor && <button type="button" className="secondary-button history-more" onClick={() => setCursor(nextCursor)}>Load more</button>}
          {legacyHistory && history.length === LEGACY_HISTORY_LIMIT && <p className="field-help">Showing the latest 100 creations while the history service updates.</p>}
          {historyError && <p className="error-message" role="alert">{historyError} <button type="button" className="text-button" onClick={() => setHistoryReload(value => value + 1)}>Try again</button></p>}
        </section> : <ProductStudio
          initialBatchId={new URLSearchParams(window.location.search).get('request') || history.find(job => job.batchId && isPending(job.status))?.batchId}
          deletedJobIds={deletedIds}
          onSelect={openPreview}
        />}
      </section>
      {preview && <CreationPreview key={preview.id} job={preview} onStatus={updateProgress} onDelete={deleteCreation} onClose={closePreview} />}
      {!requests && historyError && <p className="error-message" role="alert">{historyError} <button type="button" className="text-button" onClick={() => setHistoryReload(value => value + 1)}>Try again</button></p>}
    </div>
    <SiteFooter />
  </main>
}
