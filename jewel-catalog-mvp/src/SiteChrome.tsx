import { type MouseEvent, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useAuth } from './AuthContext'
import { authEmulatorMode, localTestGuest, sharedDemoMode } from './firebase'
import { HeaderNavigation } from './HeaderNavigation'
import { FooterInformationLinks } from './InformationLinks'
import { SupportLinks } from './Support'
import { AccountAvatar, AccountProfile, useProfilePicture } from './AccountProfile'

function isProfileBackdrop(event: MouseEvent<HTMLDialogElement>) {
  if (event.target !== event.currentTarget) return false
  const bounds = event.currentTarget.getBoundingClientRect()
  return event.clientX < bounds.left || event.clientX >= bounds.right ||
    event.clientY < bounds.top || event.clientY >= bounds.bottom
}

export function SiteHeader() {
  const { user, profile, loading, logout, wallet, walletError, account, accountError } = useAuth()
  const [open, setOpen] = useState(false)
  const [navOpen, setNavOpen] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [activeSection, setActiveSection] = useState(() => window.location.hash || '#top')
  const dialog = useRef<HTMLDialogElement>(null)
  const profileButton = useRef<HTMLButtonElement>(null)
  const pressedBackdrop = useRef(false)
  const displayName = profile?.name ?? ''
  const picture = useProfilePicture(profile)
  const profileLabel = displayName ? `View profile for ${displayName}` : 'Open your account'
  const completion = profile?.completion
  const completionLabel = completion === undefined ? '' : `, ${completion}% complete`
  const balance = wallet?.balance.toLocaleString('en-IN')
  const walletUnavailable = Boolean(walletError || accountError || (account && !account.studio_access))
  const walletStatus = balance !== undefined ? `${balance} available credits` : walletUnavailable ? 'balance unavailable' : 'loading balance'

  useLayoutEffect(() => {
    const panel = dialog.current
    const trigger = profileButton.current
    if (!panel) return
    if (!open || !trigger) {
      if (panel.open) panel.close()
      return
    }

    const alignProfile = () => {
      const { bottom, right } = trigger.getBoundingClientRect()
      panel.style.setProperty('--account-panel-top', `${bottom + 12}px`)
      panel.style.setProperty('--account-panel-edge', `${Math.min(right, window.innerWidth - 12)}px`)
    }
    if (!panel.open) panel.showModal()
    alignProfile()
    window.addEventListener('resize', alignProfile)
    window.addEventListener('scroll', alignProfile)
    return () => {
      window.removeEventListener('resize', alignProfile)
      window.removeEventListener('scroll', alignProfile)
    }
  }, [open])
  useEffect(() => { if (!user) setOpen(false) }, [user])

  useEffect(() => {
    const homeSections = ['#top', '#how-it-works', '#gallery', '#plans']
    let frame = 0
    let settleTimer = 0
    let holding = false

    // On the home page, underline the last section whose top has passed a line
    // a third of the way down the screen, below the sticky header.
    const followScroll = () => {
      frame = 0
      if (window.location.pathname !== '/') return
      const headerBottom = document.querySelector('.site-header')?.getBoundingClientRect().bottom ?? 0
      const line = headerBottom + (window.innerHeight - headerBottom) / 3
      let current = '#top'
      for (const hash of homeSections) {
        const section = document.getElementById(hash.slice(1))
        if (section && section.getBoundingClientRect().top <= line) current = hash
      }
      const atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2
      if (atBottom && document.getElementById('plans')) current = '#plans'
      setActiveSection(current)
    }
    // Keep a clicked link underlined until its smooth scroll has settled.
    const hold = (delay: number) => {
      holding = true
      window.clearTimeout(settleTimer)
      settleTimer = window.setTimeout(() => { holding = false; followScroll() }, delay)
    }
    const onScroll = () => {
      if (holding) hold(150)
      else if (!frame) frame = requestAnimationFrame(followScroll)
    }
    const updateSection = () => {
      setActiveSection(window.location.hash || '#top')
      if (window.location.pathname === '/') hold(700)
    }

    window.addEventListener('hashchange', updateSection)
    window.addEventListener('popstate', updateSection)
    window.addEventListener('jewel-section-change', updateSection)
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll, { passive: true })
    if (window.location.pathname === '/') hold(700)
    return () => {
      window.removeEventListener('hashchange', updateSection)
      window.removeEventListener('popstate', updateSection)
      window.removeEventListener('jewel-section-change', updateSection)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
      cancelAnimationFrame(frame)
      window.clearTimeout(settleTimer)
    }
  }, [])


  return <>
    {sharedDemoMode && <p className="free-test-banner demo-banner" role="status">Demo workspace · No SMS or payments · Uploads test the steps; use the sample image to try your catalog</p>}
    <header className="topbar site-header">
      <a className="brand" href="/" aria-label={authEmulatorMode ? "Jewel Studio home, test preview" : "Jewel Studio home"}><span className="brand-monogram" aria-hidden="true">J</span><span>jewel<span className="brand-light">studio</span>{authEmulatorMode && <span className="preview-label">Test preview</span>}</span></a>
      <button className="mobile-menu-toggle" type="button" aria-expanded={navOpen} aria-controls="site-navigation" onClick={() => setNavOpen(value => !value)}>{navOpen ? 'Close' : 'Menu'} <span aria-hidden="true">{navOpen ? '×' : '☰'}</span></button>
      <HeaderNavigation open={navOpen} onNavigate={() => setNavOpen(false)} path={window.location.pathname} activeSection={activeSection} />
      {user ? <div className="header-account-actions">
        <a className="header-wallet-link" href="/wallet" aria-label={`Wallet, ${walletStatus}`} aria-current={window.location.pathname.replace(/\/$/, '') === '/wallet' ? 'page' : undefined}>
          <span className="header-wallet-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="M20 9V7a2 2 0 0 0-2-2H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H5a2 2 0 0 1-2-2V7m18 5h-4a2 2 0 0 0 0 4h4" /></svg>
            {balance !== undefined && <span className="header-wallet-badge">{balance}</span>}
          </span>
        </a>
        <button ref={profileButton} className="profile-avatar" type="button" aria-label={profileLabel + completionLabel} aria-haspopup="dialog" aria-expanded={open} aria-controls="account-profile-dialog" onClick={() => { setFeedback(''); setOpen(true) }}>
          <AccountAvatar name={displayName} picture={picture} completion={completion} />
          {completion !== undefined && <span className="profile-avatar-percentage" data-complete={completion === 100} aria-hidden="true">{completion}%</span>}
        </button>
      </div> : !localTestGuest && <a className="header-signin" href="/signin">{loading ? 'Checking…' : sharedDemoMode ? 'Try demo' : 'Sign in'}</a>}
    </header>
    <dialog ref={dialog} id="account-profile-dialog" className="profile-dialog account-profile-dialog" aria-labelledby="profile-heading"
      onPointerDown={event => { pressedBackdrop.current = event.button === 0 && isProfileBackdrop(event) }}
      onPointerCancel={() => { pressedBackdrop.current = false }}
      onClick={event => {
        if (pressedBackdrop.current && isProfileBackdrop(event)) setOpen(false)
        pressedBackdrop.current = false
      }}
      onCancel={() => setOpen(false)}
      onClose={event => {
        if (event.currentTarget.open) return
        setOpen(false)
        profileButton.current?.focus({ preventScroll: true })
      }}>
      <div className="profile-dialog-heading"><h2 id="profile-heading">Your account</h2><button className="profile-close" type="button" aria-label="Close profile" onClick={() => setOpen(false)}>&times;</button></div>
      <div className="profile-dialog-body">
        {user && open && <AccountProfile key={user.uid} picture={picture} />}
        {feedback && <p className="error-message" role="alert">{feedback}</p>}
        <button className="secondary-button account-signout" type="button" onClick={() => { void logout().catch(() => setFeedback('Sign-out could not be completed. Please try again.')) }}>Sign out</button>
      </div>
    </dialog>
  </>
}

export function SiteFooter({ showCreateLink = true }: { showCreateLink?: boolean }) {
  return <footer className="footer"><a className="brand footer-brand" href="/">jewel<span className="brand-light">studio</span></a><FooterInformationLinks /><SupportLinks />{showCreateLink && <a href="/studio">Create image</a>}</footer>
}
