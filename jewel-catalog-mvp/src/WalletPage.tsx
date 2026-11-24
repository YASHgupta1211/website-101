import { useEffect, useState } from 'react'
import { useAuth } from './AuthContext'
import { API_URL } from './api'
import { SiteHeader, SiteFooter } from './SiteChrome'

type Plan = { id: string; name: string; original_price: number; price: number; credits: number }
const money = (value: number) => `₹${value.toLocaleString('en-IN')}`

export function PlansSection() {
  const [plans, setPlans] = useState<Plan[]>([])
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    void fetch(`${API_URL}/plans`, { signal: controller.signal, credentials: 'omit' }).then(async response => {
      if (!response.ok) throw new Error('Plans unavailable')
      const data = await response.json() as { plans: Plan[] }
      if (!controller.signal.aborted) setPlans(data.plans)
    }).catch(() => { if (!controller.signal.aborted) setError('Plans could not be loaded. Please try again.') })
    return () => controller.abort()
  }, [reload])
  useEffect(() => { if (plans.length > 0) window.dispatchEvent(new Event('jewel-plans-ready')) }, [plans])
  return <section className="plans-page home-plans" id="plans" tabIndex={-1} aria-labelledby="plans-title">
    <div className="plans-intro"><span className="offer-pill">Limited-period offer · Launch pricing</span><h2 id="plans-title">More photos.<br />More ways to sell.</h2><p>Choose the credits that suit your shop. <strong>1 credit = 1 generated image.</strong></p><p className="welcome-note">Set up your shop with Google and a verified phone to get 10 free credits.</p></div>
    <div className="checkout-notice" role="note">Payments are not open yet. These are our planned launch offers. You cannot be charged from this page.</div>
    {error && <p className="error-message" role="alert">{error} <button type="button" className="text-button" onClick={() => setReload(value => value + 1)}>Try again</button></p>}
    {!error && plans.length === 0 && <p role="status">Loading plans...</p>}
    <div className="plan-grid">{plans.map((plan, index) => <article key={plan.id} className={`plan-card ${index === 1 ? 'plan-featured' : ''}`} aria-labelledby={`plan-${plan.id}`}>
      <span className="plan-audience">{index === 0 ? 'A little inspiration' : index === 1 ? 'For growing shops' : 'For bigger collections'}</span>
      <h3 id={`plan-${plan.id}`}>{plan.name}</h3><div className="plan-price"><del>{money(plan.original_price)}</del><strong>{money(plan.price)}</strong></div>
      <p className="plan-credits">{plan.credits.toLocaleString('en-IN')} credits <span>· {plan.credits.toLocaleString('en-IN')} images</span></p>
      <p className="plan-per-image">{money(Math.round(plan.price / plan.credits * 100) / 100)} per image</p>
      <ul><li>Product photos or jewellery worn by a model</li><li>Your choice of outfit and style</li><li>Preview and download PNG images</li><li>Credits returned if generation fails</li></ul>
      <button type="button" className="primary-button" disabled>Buying opens soon</button>
    </article>)}</div>
    <div className="plans-footnote"><p>No purchase is needed to use your welcome credits. Mock previews do not use credits. We return the credit for failed requests.</p><a className="hero-cta" href="/studio">Generate an image</a></div>
  </section>
}

// Keep existing bookmarks working while public plans live on the homepage.
export function PlansPage() {
  useEffect(() => { window.location.replace('/#plans') }, [])
  return <main className="app-shell"><p role="status">Opening plans...</p><a href="/#plans">View plans on the homepage</a></main>
}

export function WalletPage() {
  const { wallet, walletError, refreshWallet } = useAuth()
  return <main className="app-shell"><SiteHeader /><section className="wallet-page" aria-labelledby="wallet-title">
    <div className="section-heading"><div><p className="eyebrow">YOUR IMAGE CREDITS</p><h1 id="wallet-title">Your wallet</h1></div><a className="hero-link" href="/#plans">See credit plans</a></div>
    <div className="wallet-balance-card"><span>Available credits</span><strong>{wallet ? wallet.balance.toLocaleString('en-IN') : '—'}</strong><p>1 credit = 1 generated image</p><a className="hero-cta" href={wallet && wallet.balance > 0 ? '/studio' : '/#plans'}>{wallet && wallet.balance > 0 ? 'Create an image' : 'See plans'}</a></div>
    {walletError ? <p className="error-message" role="alert">{walletError} <button type="button" className="text-button" onClick={() => void refreshWallet()}>Reload wallet</button></p> : !wallet && <p role="status">Loading your credits...</p>}
    <p className="wallet-explainer">Shop owners receive 10 welcome credits once, after Google and phone verification and shop setup. Existing balances are kept. We hold 1 credit while an image is being made. Failed requests return the credit; mock previews do not use it.</p>
    <div className="section-heading"><h2>Credit activity</h2><button type="button" className="text-button" onClick={() => void refreshWallet()}>Refresh</button></div>
    {wallet && <ul className="wallet-activity">{wallet.entries.map((entry, index) => <li key={`${entry.kind}-${entry.job_id || 'welcome'}-${index}`}><div><strong>{entry.kind === 'welcome' ? 'Welcome credits' : entry.kind === 'refund' ? 'Credit returned' : 'Image request'}</strong><span>{new Date(entry.created_at * 1000).toLocaleString()}</span></div><span className={entry.amount > 0 ? 'credit-positive' : ''}>{entry.amount > 0 ? '+' : ''}{entry.amount}</span></li>)}</ul>}
    <p className="field-help">Your latest 50 credit entries are shown. Buying credits will be available after payment setup.</p>
  </section><SiteFooter /></main>
}
