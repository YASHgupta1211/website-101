import { useState } from 'react'
import { useAuth } from './AuthContext'

export function AccountAccessNotice() {
  const { accountError, refreshAccount, logout } = useAuth()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function recover(signIn: boolean) {
    if (busy) return
    setBusy(true); setError('')
    try {
      if (signIn) await logout('/signin')
      else await refreshAccount()
    } catch { setError('Account access could not be refreshed. Please try again.') } finally { setBusy(false) }
  }
  if (!accountError) return <p role="status">Loading your shop access...</p>
  return <section className="panel account-access-notice" aria-labelledby="account-access-title">
    <h1 id="account-access-title">We could not open your shop</h1>
    <p role="alert">{accountError}</p>
    <p>Check again if the connection was interrupted. If your sign-in is no longer valid, sign in again with the same account.</p>
    <div className="suite-actions"><button className="secondary-button" disabled={busy} onClick={() => void recover(false)}>{busy ? 'Please wait...' : 'Check again'}</button><button className="text-button" disabled={busy} onClick={() => void recover(true)}>Sign in again</button></div>
    {error && <p className="error-message" role="alert">{error}</p>}
  </section>
}
