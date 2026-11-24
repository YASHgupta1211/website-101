import { useState } from 'react'
import { type Shop } from './AuthContext'
import { suiteRequest } from './suiteApi'
import { indiaDate } from './shopDate'

export function ShopFrontSettings({ shop, onSaved }: { shop: Shop; onSaved: () => Promise<void> }) {
  const [details, setDetails] = useState({ description: shop.details?.description || '', address: shop.details?.address || '', opening_hours: shop.details?.opening_hours || '', contact_phone: shop.details?.contact_phone || '' })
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
      await suiteRequest('/owner/storefront', { ...details, rate_22k: rate22 || null, rate_24k: rate24 || null, rate_date: hasRates ? rateDate : null }, 'PUT')
      await onSaved()
      setMessage('Customer page updated. Published shops show these details and rates to visitors.')
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return <section className="shop-front-settings panel" aria-labelledby="shop-front-title">
    <p className="eyebrow">YOUR CUSTOMER LANDING PAGE</p><h2 id="shop-front-title">Make your shop feel like yours.</h2>
    <p>Customers see this page when they open your shop link or scan its QR. Categories come from your published catalog products.</p>
    <form className="suite-form" onSubmit={event => { event.preventDefault(); void save() }}>
      <div className="shop-settings-grid">
        <fieldset disabled={busy}><legend>Public shop details</legend>
          <label>About your shop<textarea maxLength={500} rows={3} value={details.description} onChange={event => setDetails({ ...details, description: event.target.value })} placeholder="Tell customers a little about your jewellery and your shop." /></label>
          <label>Shop address<textarea maxLength={300} rows={2} value={details.address} onChange={event => setDetails({ ...details, address: event.target.value })} /></label>
          <label>Opening hours<input maxLength={160} value={details.opening_hours} onChange={event => setDetails({ ...details, opening_hours: event.target.value })} placeholder="Monday–Saturday, 10 am–8 pm" /></label>
          <label>Public contact number (optional)<input type="tel" autoComplete="tel" pattern="\+[1-9][0-9]{7,14}" title="Include the country code, for example +919876543210" value={details.contact_phone} onChange={event => setDetails({ ...details, contact_phone: event.target.value.replace(/[\s()-]/g, '') })} placeholder="+919876543210" /></label>
          <small>Only the number you enter here is public. Your account verification number stays private.</small>
        </fieldset>
        <fieldset disabled={busy}><legend>Daily gold rates · INR per gram</legend>
          <p>Enter your shop's rates each day. These are manually set by you, with no automatic market-price feed.</p>
          <label>22K gold · ₹ / gram<input type="number" inputMode="decimal" min="0.01" max="99999999.99" step="0.01" value={rate22} onChange={event => { setRate22(event.target.value); if (!rateDate) setRateDate(indiaDate()) }} /></label>
          <label>24K gold · ₹ / gram<input type="number" inputMode="decimal" min="0.01" max="99999999.99" step="0.01" value={rate24} onChange={event => { setRate24(event.target.value); if (!rateDate) setRateDate(indiaDate()) }} /></label>
          <label>Rate date<input type="date" required={hasRates} disabled={!hasRates} max={indiaDate()} value={hasRates ? rateDate : ''} onChange={event => setRateDate(event.target.value)} /></label>
          <button type="button" className="text-button" disabled={!hasRates} onClick={() => setRateDate(indiaDate())}>Use today's date (India)</button>
          <small>Leave a purity blank to hide it. Clear both prices to remove rates. Older dates are clearly labelled on the customer page.</small>
        </fieldset>
      </div>
      <button className="primary-button" disabled={busy}>{busy ? 'Saving customer page...' : 'Save customer page'}</button>
      {message && <p role="status">{message}</p>}{error && <p className="error-message" role="alert">{error}</p>}
    </form>
  </section>
}
