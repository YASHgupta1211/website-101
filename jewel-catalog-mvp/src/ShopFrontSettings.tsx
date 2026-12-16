import { useState } from 'react'
import { type Shop } from './AuthContext'
import { suiteRequest } from './suiteApi'
import { indiaDate } from './shopDate'

export function ShopGoldRates({ shop, onSaved }: { shop: Shop; onSaved: () => Promise<void> }) {
  const [rate22, setRate22] = useState(shop.gold_rates?.rate_22k || '')
  const [rate24, setRate24] = useState(shop.gold_rates?.rate_24k || '')
  const [rateDate, setRateDate] = useState(shop.gold_rates?.date || '')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const hasRates = Boolean(rate22 || rate24)
  async function save() {
    if (busy) return
    setBusy(true); setMessage(''); setError('')
    try {
      await suiteRequest('/owner/storefront', { rate_22k: rate22 || null, rate_24k: rate24 || null, rate_date: hasRates ? rateDate : null }, 'PATCH')
      await onSaved()
      setMessage('Gold rates saved.')
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return <form className="suite-form" onSubmit={event => { event.preventDefault(); void save() }}>
      <div className="shop-settings-grid">
        <fieldset disabled={busy}><legend>Daily gold rates · INR per gram</legend>
          <p>Enter your shop's rates each day. These are manually set by you, with no automatic market-price feed.</p>
          <label>22K gold · ₹ / gram<input type="number" inputMode="decimal" min="0.01" max="99999999.99" step="0.01" value={rate22} onChange={event => { setRate22(event.target.value); if (!rateDate) setRateDate(indiaDate()) }} /></label>
          <label>24K gold · ₹ / gram<input type="number" inputMode="decimal" min="0.01" max="99999999.99" step="0.01" value={rate24} onChange={event => { setRate24(event.target.value); if (!rateDate) setRateDate(indiaDate()) }} /></label>
          <label>Rate date<input type="date" required={hasRates} disabled={!hasRates} max={indiaDate()} value={hasRates ? rateDate : ''} onChange={event => setRateDate(event.target.value)} /></label>
          <button type="button" className="text-button" disabled={!hasRates} onClick={() => setRateDate(indiaDate())}>Use today's date (India)</button>
          <small>Leave a purity blank to hide it. Clear both prices to remove rates. Older dates are clearly labelled on the customer page.</small>
        </fieldset>
      </div>
      <div><button className="secondary-button" disabled={busy}>{busy ? 'Saving...' : 'Save gold rates'}</button></div>
      {message && <p role="status">{message}</p>}{error && <p className="error-message" role="alert">{error}</p>}
  </form>
}
