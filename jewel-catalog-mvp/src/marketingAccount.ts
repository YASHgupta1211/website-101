import { useEffect, useState } from 'react'

// Public content pages are prerendered without account data. After the page loads in the
// browser, this reads the Firebase session so the page can show who is signed in.
export type MarketingAccount = { email: string; photo: string | null } | null

export function useMarketingAccount() {
  const [account, setAccount] = useState<MarketingAccount>(null)
  useEffect(() => {
    let stop: (() => void) | undefined
    let cancelled = false
    void Promise.all([import('./firebase'), import('firebase/auth')]).then(([firebase, auth]) => {
      if (cancelled || !firebase.firebaseAuth) return
      stop = auth.onAuthStateChanged(firebase.firebaseAuth, user => {
        setAccount(user && !user.isAnonymous && user.email ? { email: user.email, photo: user.photoURL } : null)
      })
    }).catch(() => setAccount(null))
    return () => { cancelled = true; stop?.() }
  }, [])
  return account
}

// Sign out, then open the subscribe page, which asks the visitor to sign in again.
export async function switchToAnotherAccount() {
  try {
    const [firebase, auth] = await Promise.all([import('./firebase'), import('firebase/auth')])
    if (firebase.firebaseAuth) await auth.signOut(firebase.firebaseAuth)
  } catch {
    // Opening the subscribe page still lets the visitor choose an account.
  }
  window.location.assign('/business/subscribe')
}
