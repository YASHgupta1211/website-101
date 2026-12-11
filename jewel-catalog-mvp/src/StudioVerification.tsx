import { type FormEvent, useState } from 'react'
import { applyActionCode, EmailAuthProvider, linkWithCredential, sendEmailVerification, sendSignInLinkToEmail } from 'firebase/auth'
import { FirebaseError } from 'firebase/app'
import { useAuth } from './AuthContext'
import { authEmulatorMode, configuredAuth, emulatorEmailCode, emulatorEmailLink, TEST_EMAIL } from './firebase'
import { PhoneVerification } from './PhoneVerification'

export const EMAIL_LINK_OWNER = 'jewel-studio-email-link-owner'
export const EMAIL_LINK_KEY = 'jewel-studio-pending-email'

export function StudioVerification({ forShop = false }: { forShop?: boolean }) {
  const { user, refreshUser } = useAuth()
  const [email, setEmail] = useState(user?.email || (authEmulatorMode ? TEST_EMAIL : ''))
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const [message, setMessage] = useState('')

  async function sendLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!user || busy) return
    setBusy(true)
    setMessage('')
    try {
      if (user.email) {
        await sendEmailVerification(user)
        if (authEmulatorMode) {
          const code = await emulatorEmailCode(user.email, 'VERIFY_EMAIL')
          if (!code) throw new Error('Verification code unavailable')
          await applyActionCode(configuredAuth(), code)
        }
      } else if (authEmulatorMode) {
        const auth = configuredAuth()
        const address = email.trim()
        await sendSignInLinkToEmail(auth, address, {
          url: window.location.origin + '/signin',
          handleCodeInApp: true,
        })
        const link = await emulatorEmailLink(address)
        if (!link) throw new Error('Verification link unavailable')
        if (auth.currentUser?.uid !== user.uid) return
        await linkWithCredential(user, EmailAuthProvider.credentialWithLink(address, link))
      } else {
        // Bind the callback to the account that requested it in this tab.
        sessionStorage.setItem(EMAIL_LINK_OWNER, user.uid)
        await sendSignInLinkToEmail(configuredAuth(), email.trim(), {
          url: window.location.origin + '/signin?linkEmail=1',
          handleCodeInApp: true,
        })
        sessionStorage.setItem(EMAIL_LINK_KEY, email.trim())
      }
      if (authEmulatorMode) {
        await refreshUser()
      } else {
        setSent(true)
        setMessage(user.email ? 'Open the link from your email, then check verification here.' : 'Copy the link from your email and open it in this same tab to keep your current account.')
      }
    } catch (error) {
      if (error instanceof FirebaseError && ['auth/email-already-in-use', 'auth/credential-already-in-use'].includes(error.code)) {
        setMessage(authEmulatorMode
          ? 'That email belongs to another test account. Try another fictional address, such as studio2@example.invalid.'
          : 'That email belongs to another account. Use an email address you can verify on this account.')
      } else {
        setMessage(authEmulatorMode ? 'Could not verify your email. Check the address and try again.' : 'Could not send the verification link. Check your email and try again.')
      }
    } finally {
      setBusy(false)
    }
  }

  return <section className="panel auth-card">
    <h2>{forShop ? 'Verify your email and phone' : 'Verify your email'}</h2>
    <p>{forShop ? 'Verify your email and phone on this account to manage your shop.' : 'Verify your email to open Image Studio and earn your first credit.'}</p>
    {user?.emailVerified ? <p className="verification-done">Email verified</p> : <form className="auth-form" onSubmit={sendLink}>
      <label>Email address<input required type="email" autoComplete="email" maxLength={254} value={user?.email || email} readOnly={!!user?.email} disabled={busy} onChange={event => setEmail(event.target.value)} /></label>
      <button className="secondary-button" disabled={busy || sent}>{authEmulatorMode ? 'Verify email' : 'Send email verification link'}</button>
      {user?.email && !authEmulatorMode && <button className="text-button" type="button" onClick={() => void refreshUser().catch(() => setMessage('Unable to check verification. Try again.'))}>Check email verification</button>}
    </form>}
    {message && <p role="status">{message}</p>}
    {forShop && <PhoneVerification linkOnly />}
  </section>
}
