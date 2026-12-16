import { useEffect, useState } from 'react'
import { useAuth } from './AuthContext'
import { API_URL } from './api'
import { SiteHeader, SiteFooter } from './SiteChrome'
import { CreditCheckout, money, type Plan } from './CreditCheckout'

const activityLabels: Record<string, string> = {
  demo: 'Demo test credits', welcome: 'Welcome credits', onboarding_email: 'Email verified',
  onboarding_profile: 'Profile completed', onboarding_phone: 'Phone verified',
  onboarding_email_topup: 'Email reward adjustment', onboarding_profile_topup: 'Profile reward adjustment',
  onboarding_whatsapp: 'WhatsApp welcome', onboarding_whatsapp_topup: 'WhatsApp reward adjustment',
  refund: 'Credit returned',
  purchase: 'Credits purchased', cash_refund: 'Purchase refunded',
}

const planDescriptions: Record<string, string> = {
  starter: 'Get to know Jewel Studio.',
  seller: 'Scale up your jewellery photography.',
  studio: 'Compete with the big brands.',
}

export function PlansSection() {
  const [plans, setPlans] = useState<Plan[]>([])
  const [checkout, setCheckout] = useState(false)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    void fetch(`${API_URL}/plans`, { signal: controller.signal, credentials: 'omit' }).then(async response => {
      if (!response.ok) throw new Error('Plans unavailable')
      const data = await response.json() as { plans: Plan[]; checkout_enabled: boolean }
      if (!controller.signal.aborted) { setPlans(data.plans); setCheckout(data.checkout_enabled) }
    }).catch(() => { if (!controller.signal.aborted) setError('Plans could not be loaded. Please try again.') })
    return () => controller.abort()
  }, [reload])
  return <section className="plans-page home-plans" id="plans" tabIndex={-1} aria-labelledby="plans-title">
    <div className="plans-intro">
      <h2 id="plans-title">Start with a plan that suits you.</h2>
      <p><strong>Use one credit to create one image.</strong></p>
      <p className="welcome-note">Earn 5 welcome credits by verifying your profile.</p>
    </div>
    {!checkout && <div className="checkout-notice" role="note">Credit purchases are currently unavailable.</div>}
    {error && <p className="error-message" role="alert">{error} <button type="button" className="text-button" onClick={() => setReload(value => value + 1)}>Try again</button></p>}
    {!error && plans.length === 0 && <p role="status">Loading plans...</p>}
    <div className="plan-grid">{plans.map((plan, index) => <article key={plan.id} className={`plan-card ${index === 1 ? 'plan-featured' : ''}`} aria-labelledby={`plan-${plan.id}`}>
      <h3 id={`plan-${plan.id}`}>{plan.name}</h3><div className="plan-price"><strong>{money(plan.price)}</strong></div>
      <p className="plan-credits">{plan.credits.toLocaleString('en-IN')} credits</p>
      <p className="plan-per-image">{money(Math.round(plan.price / plan.credits * 100) / 100)} per image</p>
      <p className="plan-description">{planDescriptions[plan.id]}</p>
      {checkout ? <a className="hero-cta" href={`/wallet?pack=${encodeURIComponent(plan.id)}#buy-credits`}>Buy {plan.name}</a> : <button type="button" className="primary-button" disabled>Buying opens soon</button>}
    </article>)}</div>
    <article className="plans-footnote" aria-labelledby="premium-plan">
      <div>
        <h3 id="premium-plan">Premium</h3>
        <p>Get in touch for early access.</p>
      </div>
      <a className="secondary-button" href="/premium/">Early access</a>
    </article>
  </section>
}

// Keep existing bookmarks working while public plans live on the homepage.
export function PlansPage() {
  useEffect(() => { window.location.replace('/#plans') }, [])
  return <main className="app-shell"><p role="status">Opening plans...</p><a href="/#plans">View plans on the homepage</a><SiteFooter /></main>
}

export function WalletPage() {
  const { wallet, walletError, refreshWallet } = useAuth()
  return <main className="app-shell"><SiteHeader /><section className="wallet-page" aria-labelledby="wallet-title">
    <div className="section-heading"><div><p className="eyebrow">YOUR IMAGE CREDITS</p><h1 id="wallet-title">Your wallet</h1></div><a className="hero-link" href="/#plans">See credit plans</a></div>
    <div className="wallet-balance-card"><span>Available credits</span><strong>{wallet ? wallet.balance.toLocaleString('en-IN') : '—'}</strong><p>1 credit creates 1 image</p><a className="hero-cta" href={wallet && wallet.balance > 0 ? '/studio' : '/#plans'}>{wallet && wallet.balance > 0 ? 'Create image' : 'See plans'}</a></div>
    {walletError ? <p className="error-message" role="alert">{walletError} <button type="button" className="text-button" onClick={() => void refreshWallet()}>Reload wallet</button></p> : !wallet && <p role="status">Loading your credits...</p>}
    <p className="wallet-explainer">Welcome credits appear in your credit activity. Failed requests return the reserved credit. Test previews are free.</p>
    <CreditCheckout />
    <div className="section-heading"><h2>Credit activity</h2><button type="button" className="text-button" onClick={() => void refreshWallet()}>Refresh</button></div>
    {wallet && <ul className="wallet-activity">{wallet.entries.map((entry, index) => <li key={`${entry.kind}-${entry.job_id || 'wallet'}-${index}`}><div><strong>{activityLabels[entry.kind] ?? 'Image request'}</strong><span>{new Date(entry.created_at * 1000).toLocaleString()}</span></div><span className={entry.amount > 0 ? 'credit-positive' : ''}>{entry.amount > 0 ? '+' : ''}{entry.amount}</span></li>)}</ul>}
    <p className="field-help">Your latest 50 credit entries are shown.</p>
  </section><SiteFooter /></main>
}
