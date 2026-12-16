import { useEffect, useRef, useState } from 'react'
import { API_URL, apiFetch } from './api'
import { useAuth } from './AuthContext'
import { SupportLinks } from './Support'
import { StudioVerification } from './StudioVerification'
import { firebaseAuth } from './firebase'

export type Plan = { id: string; name: string; original_price: number; price: number; credits: number }
export const money = (value: number) => `₹${value.toLocaleString('en-IN')}`
type Purchase = {
  id: string; pack_id: string; amount: number; credits: number; created_at: number
  state: 'creating' | 'unavailable' | 'pending' | 'credited' | 'refunding' | 'refunded'
  key_id?: string; gateway_order?: string; payment_reference?: string; refund_reference?: string; refund_failed?: boolean
}
type RazorpayOptions = {
  key: string; order_id: string; amount: number; currency: 'INR'; name: string; description: string
  handler: () => void; modal: { ondismiss: () => void }
}
type RazorpayConstructor = new (options: RazorpayOptions) => { open: () => void; on: (event: string, handler: () => void) => void }
let checkoutScript: Promise<RazorpayConstructor> | undefined

function loadCheckout() {
  const browser = window as Window & { Razorpay?: RazorpayConstructor }
  if (browser.Razorpay) return Promise.resolve(browser.Razorpay)
  checkoutScript ??= new Promise<RazorpayConstructor>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = 'https://checkout.razorpay.com/v1/checkout.js'
    script.onload = () => browser.Razorpay ? resolve(browser.Razorpay) : reject(new Error('Checkout did not load. Try again.'))
    script.onerror = () => reject(new Error('Checkout did not load. Try again.'))
    document.head.append(script)
  }).catch(error => { checkoutScript = undefined; throw error })
  return checkoutScript
}

async function paymentRequest<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await apiFetch(path, options)
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : 'Payment details could not be checked.')
  return data as T
}

const statuses: Record<Purchase['state'], string> = {
  creating: 'Preparing checkout', unavailable: 'Checkout unavailable', pending: 'Payment pending',
  credited: 'Credits added', refunding: 'Refund in progress', refunded: 'Refunded',
}

export function CreditCheckout() {
  const { user, refreshWallet } = useAuth()
  const [plans, setPlans] = useState<Plan[]>([])
  const [enabled, setEnabled] = useState(false)
  const [orders, setOrders] = useState<Purchase[]>([])
  const [message, setMessage] = useState('')
  const [loadError, setLoadError] = useState(false)
  const [reload, setReload] = useState(0)
  const [busy, setBusy] = useState(false)
  const operation = useRef(false)
  const requestedPack = new URLSearchParams(window.location.search).get('pack')
  const verified = Boolean(user?.emailVerified && user.phoneNumber)

  useEffect(() => {
    const controller = new AbortController()
    setLoadError(false)
    void Promise.all([
      fetch(`${API_URL}/plans`, { signal: controller.signal, credentials: 'omit' }).then(async response => {
        if (!response.ok) throw new Error('Plans unavailable')
        return await response.json() as { plans: Plan[]; checkout_enabled: boolean }
      }),
      paymentRequest<Purchase[]>('/payments/orders', { signal: controller.signal }),
    ]).then(([data, purchases]) => {
      if (!controller.signal.aborted) { setPlans(data.plans); setEnabled(data.checkout_enabled); setOrders(purchases) }
    }).catch(() => { if (!controller.signal.aborted) setLoadError(true) })
    return () => controller.abort()
  }, [reload])

  function release() {
    operation.current = false
    setBusy(false)
  }

  async function updateOrder(orderId: string) {
    const order = await paymentRequest<Purchase>(`/payments/orders/${orderId}/check`, { method: 'POST' })
    setOrders(current => [order, ...current.filter(item => item.id !== order.id)])
    if (order.state === 'credited' || order.state === 'refunded') await refreshWallet()
    return order
  }

  async function openOrder(order: Purchase) {
    if (!order.key_id || !order.gateway_order) {
      setMessage('Checkout is unavailable for this purchase. Check its status below.')
      release()
      return
    }
    const Razorpay = await loadCheckout()
    if (firebaseAuth?.currentUser?.uid !== user?.uid) throw new Error('Your account changed. Open Wallet again before paying.')
    const checkout = new Razorpay({
      key: order.key_id, order_id: order.gateway_order, amount: order.amount, currency: 'INR', name: 'Jewel Studio',
      description: `${order.credits} image credits`,
      handler: () => {
        setMessage('Checking your payment…')
        void updateOrder(order.id).then(updated => setMessage(updated.state === 'credited'
          ? 'Your credits are ready.' : 'Payment is being verified. Check the status before paying again.'))
          .catch(() => setMessage('Payment status is unavailable. Check the existing purchase before paying again.')).finally(release)
      },
      modal: { ondismiss: () => { setMessage('Checkout closed. You can check the purchase below.'); release() } },
    })
    checkout.on('payment.failed', () => setMessage('Payment did not complete. Check the purchase status before trying again.'))
    checkout.open()
  }

  async function buy(packId: string) {
    if (operation.current) return
    operation.current = true
    setBusy(true)
    setMessage('')
    try {
      const order = await paymentRequest<Purchase>('/payments/orders', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pack_id: packId, request_id: crypto.randomUUID() }),
      })
      setOrders(current => [order, ...current.filter(item => item.id !== order.id)])
      await openOrder(order)
    } catch (error) {
      setMessage((error as Error).message)
      setReload(value => value + 1)
      release()
    }
  }

  async function check(order: Purchase, resume = false) {
    if (operation.current) return
    operation.current = true
    setBusy(true)
    setMessage('')
    try {
      const updated = await updateOrder(order.id)
      if (resume && updated.state === 'pending') { await openOrder(updated); return }
      setMessage(statuses[updated.state])
    } catch (error) { setMessage((error as Error).message) }
    release()
  }

  return <section className="wallet-purchases" id="buy-credits" aria-labelledby="buy-credits-heading">
    <h2 id="buy-credits-heading">Buy credits</h2>
    {loadError ? <p role="alert">Purchases could not be loaded. <button className="text-button" type="button" onClick={() => setReload(value => value + 1)}>Try again</button></p>
      : enabled && !verified ? <StudioVerification />
        : !enabled && <p>Credit purchases are currently unavailable.</p>}
    {enabled && verified && !loadError && <>
      <p>One-time payment in INR. <a href="/refunds">Terms and refunds</a></p>
      <div className="wallet-pack-grid">{plans.map(plan => <article className={requestedPack === plan.id ? 'wallet-pack wallet-pack-selected' : 'wallet-pack'} key={plan.id}>
        <h3>{plan.name}</h3>
        <p>{plan.credits.toLocaleString('en-IN')} credits</p>
        <button type="button" className="primary-button" disabled={busy} onClick={() => void buy(plan.id)}>Pay {money(plan.price)}</button>
      </article>)}</div>
    </>}
    {message && <p role="status">{message}</p>}
    {orders.length > 0 && <>
      <h3>Purchases and receipts</h3>
      {orders.map(order => <details className="wallet-purchase" key={order.id}>
        <summary>{order.credits.toLocaleString('en-IN')} credits · {money(order.amount / 100)} · {statuses[order.state]}</summary>
        <p>Purchase reference: <strong>{order.id}</strong></p>
        <p>{new Date(order.created_at * 1000).toLocaleString('en-IN')}</p>
        {order.payment_reference && <p>Payment reference: {order.payment_reference}</p>}
        {order.refund_reference && <p>{order.refund_failed ? 'Refund failed. Contact support. Reference: ' : 'Refund reference: '}{order.refund_reference}</p>}
        <div className="suite-actions">
          {['pending', 'refunding'].includes(order.state) && <button className="text-button" type="button" disabled={busy} onClick={() => void check(order)}>Check status</button>}
          {enabled && verified && order.state === 'pending' && <button className="text-button" type="button" disabled={busy} onClick={() => void check(order, true)}>Resume checkout</button>}
          <SupportLinks />
        </div>
      </details>)}
    </>}
  </section>
}
