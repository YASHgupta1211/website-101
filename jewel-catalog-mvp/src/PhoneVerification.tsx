import { useEffect, useRef, useState } from 'react'
import { linkWithPhoneNumber, RecaptchaVerifier, signInWithPhoneNumber, type ConfirmationResult } from 'firebase/auth'
import { configuredAuth, authEmulatorMode, emulatorPhoneCode, sharedDemoMode, TEST_PHONE } from './firebase'
import { useAuth } from './AuthContext'
import { phoneAuthError } from './phoneAuthErrors'
import { formatPhone, PhoneNumberInput } from './PhoneNumberInput'

export function PhoneVerification({ onVerified, linkOnly = false }: { onVerified?: () => void; linkOnly?: boolean }) {
  const { user, refreshUser } = useAuth()
  const [phone, setPhone] = useState(authEmulatorMode ? TEST_PHONE : '+91')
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
  if (sharedDemoMode) return <p className="field-help">Demo only: no phone number is collected and no SMS or callback is sent.</p>
  if (user?.phoneNumber) return <p className="verification-done">Phone verified: {formatPhone(user.phoneNumber)}</p>
  async function submit() {
    if (submitting.current) return
    if ((!authEmulatorMode && !consent) || !/^\+[1-9]\d{7,14}$/.test(phone)) { setError(authEmulatorMode ? 'Choose your country code and enter your mobile number.' : 'Enter your mobile number and tick the box to receive a verification SMS.'); return }
    submitting.current = true; setBusy(true); setError(''); setErrorCode('')
    try {
      const signedIn = configuredAuth().currentUser
      if (linkOnly && (!user || signedIn?.uid !== user.uid)) {
        setError('Your session changed. Sign in again to verify your phone.')
        return
      }
      if (signedIn?.phoneNumber) {
        await refreshUser()
        onVerified?.()
        return
      }
      if (confirmation) {
        await confirmation.confirm(code)
        await refreshUser()
        onVerified?.()
      } else {
        verifier.current?.clear()
        verifier.current = new RecaptchaVerifier(configuredAuth(), captcha.current!, { size: 'invisible' })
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
    <PhoneNumberInput value={phone} onChange={setPhone} disabled={busy || !!confirmation} />
    {!authEmulatorMode && <label className="consent-line"><input type="checkbox" checked={consent} disabled={busy} onChange={event => setConsent(event.target.checked)} /><span>I agree to receive a verification SMS. My number is sent to Google for sign-in and abuse prevention. Message rates may apply.</span></label>}
    {confirmation && <label>{authEmulatorMode ? "Verification code" : "SMS code"}<input value={code} autoComplete="one-time-code" inputMode="numeric" onChange={event => setCode(event.target.value)} /></label>}
    <div ref={captcha} />
    {authEmulatorMode && confirmation && <p className="field-help">{demoCode ? <>Verification code: <strong>{demoCode}</strong></> : 'Check the local Auth log for your verification code.'}</p>}
    <button className="primary-button" type="button" disabled={busy || (!confirmation && cooldown > 0)} onClick={() => void submit()}>{busy ? 'Please wait...' : confirmation ? 'Verify phone' : cooldown ? `Send again in ${cooldown}s` : 'Send code'}</button>
    {confirmation && <button className="text-button" type="button" disabled={busy || cooldown > 0} onClick={() => { setConfirmation(null); setCode(''); verifier.current?.clear() }}>{cooldown ? `New code available in ${cooldown}s` : 'Use another number or request a new code'}</button>}
    {error && <div role="alert"><p className="error-message">{error}</p>{errorCode && <details className="field-help"><summary>Error code for support</summary><code>{errorCode}</code></details>}</div>}
  </div>
}
