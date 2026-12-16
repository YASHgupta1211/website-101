import { useEffect, useRef, useState } from 'react'
import { informationLinks } from './InformationLinks'

type Props = {
  open: boolean
  onNavigate: () => void
  path: string
  activeSection?: string
}

export function HeaderNavigation({ open, onNavigate, path, activeSection = '#top' }: Props) {
  const [more, setMore] = useState<'hover' | 'pinned' | null>(null)
  const disclosure = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const currentSection = (hash: string) => path === '/' && activeSection === hash ? 'location' as const : undefined
  const currentPath = path.replace(/\/+$/, '')
  const exploring = /^\/(learn|watch)\//.test(path)
  const informationActive = exploring || Object.values(informationLinks).some(link => link.href.replace(/\/$/, '') === currentPath)

  useEffect(() => {
    if (!more) return
    function closeOutside(event: PointerEvent) {
      if (event.target instanceof Node && !disclosure.current?.contains(event.target)) setMore(null)
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      if (disclosure.current?.contains(document.activeElement)) {
        event.preventDefault()
        trigger.current?.focus()
      }
      setMore(null)
    }
    document.addEventListener('pointerdown', closeOutside)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [more])

  return <nav id="site-navigation" className={`page-navigation grouped-navigation${open ? ' is-open' : ''}`} aria-label="Main navigation" onClick={event => {
    if (event.target instanceof Element && event.target.closest('a[href]')) onNavigate()
  }}>
    <div className="header-product-links">
      <a href="/#top" aria-current={currentSection('#top')}>Home</a>
      <a href="/#how-it-works" aria-current={currentSection('#how-it-works')}>How it works</a>
      <a href="/#gallery" aria-current={currentSection('#gallery')}>Examples</a>
      <a href="/#plans" aria-current={currentSection('#plans')}>Plans</a>
    </div>
    <div className="header-secondary-links">
      <div ref={disclosure} className="header-more"
        onPointerEnter={event => { if (event.pointerType === 'mouse' && window.matchMedia('(hover: hover)').matches) setMore(value => value ?? 'hover') }}
        onPointerLeave={event => { if (event.pointerType === 'mouse' && !event.currentTarget.contains(document.activeElement)) setMore(value => value === 'hover' ? null : value) }}
        onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setMore(null) }}>
        <button ref={trigger} className={`header-more-trigger${informationActive ? ' is-current' : ''}`} type="button" aria-expanded={more !== null}
          aria-controls="more-navigation" onClick={event => setMore(value => value === 'pinned' || (value === 'hover' && event.detail === 0) ? null : 'pinned')}>
          More <svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4" /></svg>
        </button>
        <ul id="more-navigation" className="header-more-links" hidden={!more}>
          {Object.values(informationLinks).map(({ href, label }) => <li key={href}>
            <a href={href} onClick={() => setMore(null)} aria-current={href.replace(/\/$/, '') === currentPath ? 'page' : href === informationLinks.explore.href && exploring ? 'location' : undefined}>{label}</a>
          </li>)}
        </ul>
      </div>
      <a className="premium-nav-link" href="/premium/" aria-current={currentPath === '/premium' ? 'page' : undefined}>
        <span aria-hidden="true">&#10022;</span> Premium
      </a>
    </div>
    <a className="dashboard-nav-link" href="/studio" aria-current={currentPath === '/studio' ? 'page' : undefined}>Create image</a>
  </nav>
}

