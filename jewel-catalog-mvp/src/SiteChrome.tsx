import { type FormEvent, useEffect, useRef, useState } from 'react'
import { useAuth } from './AuthContext'
import { authEmulatorMode } from './firebase'

export function SiteHeader({ studio = false }: { studio?: boolean }) {
  const { user, profile, profileError, loading, updateProfile, logout, wallet, walletError, refreshWallet, account, accountError, generationMode } = useAuth()
  const [draft, setDraft] = useState({ name: '', business: '' })
  const [open, setOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [activeSection, setActiveSection] = useState(() => window.location.hash || '#top')
  const dialog = useRef<HTMLDialogElement>(null)
  const profileButton = useRef<HTMLButtonElement>(null)
  const displayName = profile?.name || user?.displayName || ''
  const initials = displayName.trim().split(/\s+/).filter(Boolean).slice(0, 2).map(word => word[0]).join('').toUpperCase()

  useEffect(() => {
    if (open && !dialog.current?.open) dialog.current?.showModal()
    else if (!open && dialog.current?.open) dialog.current.close()
  }, [open])
  useEffect(() => { if (!user) setOpen(false) }, [user])

  useEffect(() => {
    const updateSection = () => setActiveSection(window.location.hash || '#top')
    window.addEventListener('hashchange', updateSection)
    window.addEventListener('popstate', updateSection)
    window.addEventListener('jewel-section-change', updateSection)
    return () => {
      window.removeEventListener('hashchange', updateSection)
      window.removeEventListener('popstate', updateSection)
      window.removeEventListener('jewel-section-change', updateSection)
    }
  }, [])

  const currentSection = (hash: string) => window.location.pathname === '/' && activeSection === hash ? 'location' as const : undefined

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setFeedback('')
    try {
      await updateProfile(draft.name.trim(), draft.business.trim())
      setFeedback('Your account details have been saved.')
    } catch {
      setFeedback('Your details could not be saved. Please try again.')
    } finally { setSaving(false) }
  }

  return <>
    {authEmulatorMode && <p className="free-test-banner" role="status">Demo sign-in · No SMS sent · {generationMode === 'real' ? 'Live images: API calls are billed' : generationMode === 'mock' ? 'Mock images: no image charges' : 'Checking image mode...'}</p>}
    <header className="topbar site-header">
      <a className="brand" href="/" aria-label="Jewel Studio home"><span className="brand-monogram" aria-hidden="true">J</span><span>jewel<span className="brand-light">studio</span></span></a>
      <nav className="page-navigation" aria-label="Main navigation">
        <a href="/#top" aria-current={currentSection('#top')}>Home</a>
        <a className="section-nav-link" href="/#how-it-works" aria-current={currentSection('#how-it-works')}>How it works</a>
        <a className="section-nav-link" href="/#gallery" aria-current={currentSection('#gallery')}>Examples</a>
        <a className="section-nav-link" href="/#plans" aria-current={currentSection('#plans')}>Plans</a>
        <a className="section-nav-link" href="/about/">About us</a>
        <a className="dashboard-nav-link" href="/studio" aria-current={studio ? 'page' : undefined}>Generate image</a>
      </nav>
      {user ? <button ref={profileButton} className="profile-avatar" type="button" aria-label={displayName ? `View profile for ${displayName}` : 'Open your account'} aria-haspopup="dialog" onClick={() => { setDraft({ name: profile?.name || user.displayName || '', business: profile?.business || '' }); setFeedback(''); setOpen(true) }}>
        {initials || <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><circle cx="12" cy="8" r="3.5" /><path d="M5 21v-2a7 7 0 0 1 14 0v2" /></svg>}
      </button> : <a className="header-signin" href="/signin">{loading ? 'Checking sign-in...' : 'Sign in'}</a>}
    </header>
    <dialog ref={dialog} className="profile-dialog" aria-labelledby="profile-heading" aria-describedby="profile-description" onCancel={() => setOpen(false)} onClose={() => { setOpen(false); profileButton.current?.focus() }}>
      <div className="profile-dialog-heading"><div><p className="eyebrow">YOUR WORKSPACE</p><h2 id="profile-heading">Your account</h2></div><button className="profile-close" type="button" aria-label="Close profile" onClick={() => setOpen(false)}>&times;</button></div>
      <p id="profile-description">These details belong to your signed-in account.</p>
      {user && <section className="profile-workspace" aria-label="Your account workspace">
        <a className="profile-wallet" href="/wallet" aria-current={window.location.pathname === '/wallet' ? 'page' : undefined}>
          <span><strong>Your wallet</strong><small>{account?.studio_access ? 'Available image credits' : 'Complete shop setup to activate'}</small></span>
          <span className="profile-balance">{wallet ? wallet.balance.toLocaleString('en-IN') : walletError || accountError ? 'Unavailable' : account && !account.studio_access ? 'Not activated' : 'Loading...'}</span>
        </a>
        {walletError && <p className="field-help">{walletError} <button className="text-button" type="button" onClick={() => void refreshWallet()}>Reload wallet</button></p>}
        <nav className="profile-account-links" aria-label="Account navigation">
          <a href="/business">{account?.shop ? 'My shop' : 'Set up my shop'}<span aria-hidden="true">&rarr;</span></a>
          {account?.shop && <><a href="/business/catalog">My catalog<span aria-hidden="true">&rarr;</span></a><a href="/business/customers">My customers<span aria-hidden="true">&rarr;</span></a></>}
          {account?.admin && <a href="/admin/leads">Platform leads<span aria-hidden="true">&rarr;</span></a>}
        </nav>
      </section>}
      <form onSubmit={saveProfile} className="profile-form">
        <label>Your name<input autoFocus name="name" autoComplete="name" maxLength={80} disabled={saving} value={draft.name} onChange={event => setDraft({ ...draft, name: event.target.value })} /></label>
        <label>Business name<input name="business" autoComplete="organization" maxLength={120} disabled={saving} value={draft.business} onChange={event => setDraft({ ...draft, business: event.target.value })} /></label>
        <label>Email address<input type="email" readOnly value={user?.email || ''} /></label>
        {user?.phoneNumber && <label>Verified phone<input type="tel" readOnly value={user.phoneNumber} /></label>}
        <button className="primary-button" type="submit" disabled={saving}>{saving ? 'Saving...' : 'Save details'}</button>
        {feedback && <p className="profile-feedback" role="status">{feedback}</p>}
        {profileError && <p className="error-message" role="alert">{profileError}</p>}
      </form>
      <button className="secondary-button account-signout" type="button" disabled={saving} onClick={() => { void logout().catch(() => setFeedback('Sign-out could not be completed. Please try again.')) }}>Sign out</button>
    </dialog>
  </>
}

export function SiteFooter() {
  return <footer className="footer"><a className="brand footer-brand" href="/">jewel<span className="brand-light">studio</span></a><a href="/about/">About us</a><a href="/learn/">Product guides</a><a href="/privacy">Privacy & photos</a><a href="/studio">Generate image</a></footer>
}
