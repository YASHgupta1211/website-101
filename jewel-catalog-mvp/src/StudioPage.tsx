import { useCallback, useEffect, useRef, useState } from 'react'
import { useAuth } from './AuthContext'
import { CreationPreview, type CreationProgress } from './CreationPreview'
import { ProductStudio } from './ProductStudio'
import { SiteFooter, SiteHeader } from './SiteChrome'
import { apiFetch } from './api'
import { DEFAULT_PREFERENCES, isPending, type JobStatus, type Preferences, type SavedJob } from './generationTypes'
import { HistoryList } from './HistoryList'

export type HistoryView = 'creations' | 'failed'

// A small dropdown beside the page heading. It is a disclosure, not a modal: the page stays usable behind it.
function StudioMenu({ list }: { list?: HistoryView }) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLElement>(null)

  useEffect(() => {
    if (!open) return
    panel.current?.querySelector<HTMLElement>('[aria-current="page"]')?.focus()
    function outside(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    function escape(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      setOpen(false)
      trigger.current?.focus()
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  return <div ref={root} className="studio-menu-wrap" onBlur={event => {
    // Tabbing out of the menu closes it.
    if (event.relatedTarget && !root.current?.contains(event.relatedTarget)) setOpen(false)
  }}>
    <button ref={trigger} className="studio-menu-trigger" type="button" aria-label="Studio menu" aria-expanded={open} aria-controls="studio-menu" onClick={() => setOpen(value => !value)}>
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
    </button>
    <nav ref={panel} id="studio-menu" className="studio-menu" aria-label="Studio menu" hidden={!open} onClick={event => {
      const link = event.target instanceof Element ? event.target.closest('a') : null
      if (!link || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      if (link.getAttribute('aria-current') === 'page') event.preventDefault()
      setOpen(false)
    }}>
      <a className="studio-menu-link" href="/studio" aria-current={list ? undefined : 'page'}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden="true"><path d="M12 3l2.3 6.7L21 12l-6.7 2.3L12 21l-2.3-6.7L3 12l6.7-2.3L12 3Z" /></svg>
        Create image
      </a>
      <a className="studio-menu-link" href="/studio/requests" aria-current={list === 'creations' ? 'page' : undefined}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden="true"><path d="M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm-1 13 6-6 5 5 3-3 4 4M16 7h.01" /></svg>
        Recent creations
      </a>
      <a className="studio-menu-link" href="/studio/failed" aria-current={list === 'failed' ? 'page' : undefined}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M12 7.5v5.5M12 16.5h.01" /></svg>
        Failed requests
      </a>
    </nav>
  </div>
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

export function StudioPage({ list }: { list?: HistoryView }) {
  const requests = !!list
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
  // True while the studio shows a submitted request instead of the create form.
  const [tracking, setTracking] = useState(false)
  const opener = useRef<HTMLButtonElement | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const visibleHistory = history.filter(job => !deletedIds.has(job.id))

  useEffect(() => {
    const controller = new AbortController()
    const query = new URLSearchParams(list === 'failed' ? { view: 'failed' } : {})
    if (cursor) query.set('cursor', cursor)
    const path = requests ? '/jobs/history' + (query.toString() ? '?' + query.toString() : '') : '/jobs'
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
      // The older list endpoint has no failed filter, so split it here.
      const jobs = (Array.isArray(data) ? data : data.jobs).map(savedCreation)
        .filter(job => !useLegacyHistory || (job.status === 'failed') === (list === 'failed'))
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
  }, [cursor, historyReload, list, requests])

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
      {/* One compact row above the panel: the menu, then a greeting or the page name in small text.
          On the create view the heading is for screen readers only; the panel's first step says what to do. */}
      <section className="workspace-intro studio-intro" id="studio" aria-labelledby="studio-heading">
        <div className="studio-title-row">
          <StudioMenu list={list} />
          {!requests && !tracking && <p className="studio-greeting">{firstName ? `Hi, ${firstName}` : 'Hi'}</p>}
          <h1 ref={heading} tabIndex={-1} id="studio-heading" className={requests || tracking ? 'studio-page-name' : 'sr-only'}>{list === 'failed' ? 'Failed requests' : requests ? 'Recent creations' : tracking ? 'Your images' : 'Create your image'}</h1>
        </div>
      </section>
      <section className="workspace product-workspace" aria-label={requests ? 'Saved creations' : 'Catalog generator'}>
        {requests ? <section className="panel history-panel" id="requests" aria-label="Creation history">
          {visibleHistory.length > 0 && <HistoryList jobs={visibleHistory} failedView={list === 'failed'} onOpen={openPreview} />}
          {!loading && !historyError && !visibleHistory.length && <p className="history-empty">{list === 'failed' ? 'No failed requests.' : 'Your creations will appear here after you make your first image request.'}</p>}
          {loading && <p className="history-empty" role="status">Loading creations…</p>}
          {!loading && !historyError && nextCursor && <button type="button" className="secondary-button history-more" onClick={() => setCursor(nextCursor)}>Load more</button>}
          {legacyHistory && history.length === LEGACY_HISTORY_LIMIT && <p className="field-help">Showing the latest 100 creations while the history service updates.</p>}
          {historyError && <p className="error-message" role="alert">{historyError} <button type="button" className="text-button" onClick={() => setHistoryReload(value => value + 1)}>Try again</button></p>}
        </section> : <ProductStudio
          initialBatchId={new URLSearchParams(window.location.search).get('request') || history.find(job => job.batchId && isPending(job.status))?.batchId}
          deletedJobIds={deletedIds}
          onSelect={openPreview}
          onTrackingChange={setTracking}
        />}
      </section>
      {preview && <CreationPreview key={preview.id} job={preview} onStatus={updateProgress} onDelete={deleteCreation} onClose={closePreview} />}
      {!requests && historyError && <p className="error-message" role="alert">{historyError} <button type="button" className="text-button" onClick={() => setHistoryReload(value => value + 1)}>Try again</button></p>}
    </div>
    <SiteFooter />
  </main>
}
