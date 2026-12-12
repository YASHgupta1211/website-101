import { useEffect, useState } from 'react'
import { useAuth } from './AuthContext'
import { suiteRequest } from './suiteApi'
import { hasSupportContact, SupportLinks } from './Support'
import { ShopJourney } from './ShopJourney'
import { formatPhone } from './PhoneNumberInput'
import { journeyStep } from './premiumJourney'

type Subscription = {
  mode: 'off' | 'mock'
  active_until: number | null
  plan: { name: string; period_days: number; currency: string; price: number | null }
}

const features = [
  'Your own shop link and QR code to share with customers',
  'Your photos in neat tiles that are easy to browse on a phone',
  'Customers can save favourites and ask about a piece on WhatsApp',
  'Today\'s gold rates at the top of your shop page',
  'Uses the photos you finish in Image Studio, at no extra cost',
]

export function PremiumSubscribe() {
  const { user, account, refreshAccount, logout } = useAuth()
  const [state, setState] = useState<Subscription | null>(null)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setError('')
    void suiteRequest<Subscription>('/subscription', undefined, 'GET', controller.signal)
      .then(value => { if (!controller.signal.aborted) setState(value) })
      .catch(err => { if (!controller.signal.aborted) setError((err as Error).message) })
    return () => controller.abort()
  }, [reload])

  async function subscribe() {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await suiteRequest('/subscription/mock', undefined, 'POST')
      await refreshAccount()
      window.location.assign('/business')
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  const active = (state?.active_until ?? 0) > Date.now() / 1000
  const price = state?.plan.price
    ? new Intl.NumberFormat('en-IN', { style: 'currency', currency: state.plan.currency, maximumFractionDigits: 0 }).format(state.plan.price)
    : ''

  return <section className="premium-subscribe" aria-labelledby="premium-subscribe-title">
    <ShopJourney account={account} current={journeyStep.premium} />
    <p className="eyebrow">Step 1 of 6</p>
    <h1 id="premium-subscribe-title">{active ? 'Your Premium plan is on' : 'Start Premium to open your shop'}</h1>
    {user && <p className="premium-account-line">Signed in as <strong>{user.email || formatPhone(user.phoneNumber)}</strong>. {active ? 'Premium is on this account.' : 'Premium will be added to this account.'} <button type="button" className="text-button" disabled={busy} onClick={() => void logout('/business/subscribe')}>Use a different account</button></p>}
    {!active && <p>Premium gives you your own shop page to share with customers. After you start, we&apos;ll help you add your shop details and photos. Customers can&apos;t see anything until you make your shop live.</p>}
    {error && <p role="alert" className="error-message">{error} {!state && <button type="button" className="text-button" onClick={() => setReload(value => value + 1)}>Try again</button>}</p>}
    {!state && !error && <p role="status">Checking your plan...</p>}
    {state && <article className="panel premium-plan">
      <h2>{state.plan.name}</h2>
      <p className="premium-price">{price ? <>{price}<span> / {state.plan.period_days} days</span></> : 'Pricing announced at launch'}</p>
      <ul>{features.map(feature => <li key={feature}>{feature}</li>)}</ul>
      {active ? <>
        <p>Your Premium plan runs until {new Date(state.active_until! * 1000).toLocaleDateString()}.</p>
        <a className="primary-button" href="/business">{account?.shop ? 'Go to my shop' : 'Next: add shop details'} <span aria-hidden="true">→</span></a>
      </> : state.mode === 'mock' ? <>
        <p className="premium-test-note">Test mode: you won&apos;t be charged. Your plan runs for {state.plan.period_days} days.</p>
        <button type="button" className="primary-button" disabled={busy} onClick={() => void subscribe()}>{busy ? 'Starting...' : 'Start Premium (test)'}</button>
      </> : <>
        <p>Premium is not open to everyone yet.{hasSupportContact ? ' Contact us and we\'ll turn it on for your shop.' : ' Check back soon.'}</p>
        {hasSupportContact && <div className="suite-actions"><SupportLinks /></div>}
      </>}
    </article>}
  </section>
}
