import { useEffect, useRef, useState } from 'react'
import { GoogleAuthProvider, linkWithPhoneNumber, linkWithPopup, RecaptchaVerifier, signInWithPhoneNumber, type ConfirmationResult } from 'firebase/auth'
import { configuredAuth, authEmulatorMode, emulatorPhoneCode } from './firebase'
import { useAuth } from './AuthContext'
import { phoneAuthError } from './phoneAuthErrors'

export function GoogleLink() {
  const { user, refreshUser } = useAuth()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (user?.providerData.some(provider => provider.providerId === 'google.com')) return <p className="verification-done">Google account linked</p>
  return <div><button className="secondary-button" type="button" disabled={busy || !user} onClick={() => {
    if (!user) return
    setBusy(true); setError('')
    void linkWithPopup(user, new GoogleAuthProvider()).then(() => refreshUser()).catch(() => setError('Google could not be linked. If it belongs to another account, sign in to that account instead. Accounts will not be merged.')).finally(() => setBusy(false))
  }}>{busy ? 'Linking...' : 'Link your Google account'}</button>{error && <p role="alert" className="error-message">{error}</p>}</div>
}

export function PhoneVerification({ onVerified }: { onVerified?: () => void }) {
  const { user, refreshUser } = useAuth()
  const [phone, setPhone] = useState(authEmulatorMode ? '+16505550123' : '+91')
  const [code, setCode] = useState('')
  const [consent, setConsent] = useState(false)
  const [confirmation, setConfirmation] = useState<ConfirmationResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [errorCode, setErrorCode] = useState('')
  const [demoCode, setDemoCode] = useState('')
  const [cooldown, setCooldown] = useState(0)
  const verifier = useRef<RecaptchaVerifier | null>(null)
  const captcha = useRef<HTMLDivElement>(null)
  const submitting = useRef(false)
  useEffect(() => () => verifier.current?.clear(), [])
  useEffect(() => {
    if (!cooldown) return
    const timer = setTimeout(() => setCooldown(value => value - 1), 1000)
    return () => clearTimeout(timer)
  }, [cooldown])
  if (user?.phoneNumber) return <p className="verification-done">Phone verified: {user.phoneNumber}</p>
  async function submit() {
    if (submitting.current) return
    if (!consent || !/^\+[1-9]\d{7,14}$/.test(phone)) { setError('Enter a number with country code and agree to receive a verification SMS.'); return }
    submitting.current = true; setBusy(true); setError(''); setErrorCode('')
    try {
      if (confirmation) {
        await confirmation.confirm(code)
        await refreshUser()
        onVerified?.()
      } else {
        verifier.current?.clear()
        verifier.current = new RecaptchaVerifier(configuredAuth(), captcha.current!, { size: 'invisible' })
        const signedIn = configuredAuth().currentUser
        setConfirmation(signedIn ? await linkWithPhoneNumber(signedIn, phone, verifier.current) : await signInWithPhoneNumber(configuredAuth(), phone, verifier.current))
        setCooldown(60)
        if (authEmulatorMode) {
          try { setDemoCode(await emulatorPhoneCode(phone)) } catch { setDemoCode('') }
        }
      }
    } catch (err) {
      const failure = phoneAuthError(err)
      setError(failure.message); setErrorCode(failure.code)
      if (!confirmation || failure.expired) { verifier.current?.clear(); verifier.current = null }
      if (failure.expired) { setConfirmation(null); setCode(''); setCooldown(0) }
      if (failure.limited) setCooldown(60)
    } finally { submitting.current = false; setBusy(false) }
  }
  return <div className="phone-verification">
    <label>Phone number<input type="tel" autoComplete="tel" value={phone} disabled={busy || !!confirmation} onChange={event => setPhone(event.target.value)} /></label>
    <label className="consent-line"><input type="checkbox" checked={consent} disabled={busy} onChange={event => setConsent(event.target.checked)} /><span>I agree to receive a verification SMS. My number is sent to Google for sign-in and abuse prevention. Message rates may apply.</span></label>
    {confirmation && <label>SMS code<input value={code} autoComplete="one-time-code" inputMode="numeric" onChange={event => setCode(event.target.value)} /></label>}
    <div ref={captcha} />
    {authEmulatorMode && <p className="free-test-note">Free test: no SMS is sent. {demoCode ? <>Your test code is <strong>{demoCode}</strong>.</> : 'Use a fictional number. The test code will appear here after Send code.'}</p>}
    <button className="primary-button" type="button" disabled={busy || (!confirmation && cooldown > 0)} onClick={() => void submit()}>{busy ? 'Please wait...' : confirmation ? 'Verify phone' : cooldown ? `Send again in ${cooldown}s` : 'Send code'}</button>
    {confirmation && <button className="text-button" type="button" disabled={busy || cooldown > 0} onClick={() => { setConfirmation(null); setCode(''); verifier.current?.clear() }}>{cooldown ? `New code available in ${cooldown}s` : 'Use another number or request a new code'}</button>}
    {error && <div role="alert"><p className="error-message">{error}</p>{errorCode && <details className="field-help"><summary>Error code for support</summary><code>{errorCode}</code></details>}</div>}
  </div>
}
