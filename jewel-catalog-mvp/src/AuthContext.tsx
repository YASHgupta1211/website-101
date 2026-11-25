import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from 'react'
import { onIdTokenChanged, signOut, type User } from 'firebase/auth'
import { apiFetch, API_URL } from './api'
import { firebaseAuth, authConfigured } from './firebase'

export type Profile = { uid: string; name: string; business: string; email: string; phone: string; email_verified: boolean }
export type Wallet = { balance: number; welcome_credits: number; entries: { amount: number; kind: string; job_id: string | null; created_at: number }[] }
export type ShopDetails = { description: string; address: string; opening_hours: string; contact_phone: string }
export type GoldRates = { rate_22k: string | null; rate_24k: string | null; date: string; updated_at: number }
export type Shop = { id: string; name: string; slug: string; colour: string; published: boolean; details?: Partial<ShopDetails>; gold_rates?: GoldRates | null }
export type Account = { shop: Shop | null; studio_access: boolean; legacy_owner: boolean; admin: boolean }
type AuthState = {
  generationMode: 'mock' | 'real' | null
  account: Account | null; accountError: string; refreshAccount: () => Promise<void>
  user: User | null; loading: boolean; verified: boolean; configured: boolean
  profile: Profile | null; profileError: string
  wallet: Wallet | null; walletError: string; refreshWallet: () => Promise<void>
  refreshUser: () => Promise<void>
  updateProfile: (name: string, business: string) => Promise<void>
  logout: (redirect?: string) => Promise<void>
}
const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<{ user: User | null; loading: boolean; revision: number }>({ user: null, loading: authConfigured, revision: 0 })
  const [profile, setProfile] = useState<Profile | null>(null)
  const [profileError, setProfileError] = useState('')
  const [generationMode, setGenerationMode] = useState<'mock' | 'real' | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    void fetch(API_URL + '/generation-settings', { signal: controller.signal, cache: 'no-store', credentials: 'omit' }).then(async response => {
      if (!response.ok) return
      const value = await response.json() as { mode: string }
      if (!controller.signal.aborted && (value.mode === 'mock' || value.mode === 'real')) setGenerationMode(value.mode)
    }).catch(() => { /* Unknown mode must not be advertised as free. */ })
    return () => controller.abort()
  }, [])
  const [walletState, setWalletState] = useState<{ uid: string; value: Wallet } | null>(null)
  const [walletError, setWalletError] = useState('')
  const [accountState, setAccountState] = useState<{ uid: string; value: Account } | null>(null)
  const [accountError, setAccountError] = useState('')
  const accountUid = session.user?.uid || ''
  const refreshAccount = useCallback(async (signal?: AbortSignal) => {
    if (!accountUid) return
    try {
      const response = await apiFetch('/suite/account', { signal })
      if (!response.ok) throw new Error('Account unavailable')
      const value = await response.json() as Account
      if (!signal?.aborted && firebaseAuth?.currentUser?.uid === accountUid) {
        setAccountState({ uid: accountUid, value }); setAccountError('')
      }
    } catch {
      if (!signal?.aborted && firebaseAuth?.currentUser?.uid === accountUid) {
        setAccountState(null); setAccountError('Your shop access could not be loaded. Please try again.')
      }
    }
  }, [accountUid])
  useEffect(() => {
    setAccountState(null); setAccountError('')
    const controller = new AbortController()
    void refreshAccount(controller.signal)
    return () => controller.abort()
  }, [refreshAccount, session.revision])
  const account = accountState?.uid === session.user?.uid ? accountState?.value || null : null
  const walletUid = account?.studio_access && session.user && (session.user.emailVerified || session.user.phoneNumber) ? session.user.uid : ''
  const refreshWallet = useCallback(async (signal?: AbortSignal) => {
    if (!walletUid) return
    try {
      const response = await apiFetch('/wallet', { signal })
      if (!response.ok) throw new Error('Wallet unavailable')
      const value = await response.json() as Wallet
      if (!signal?.aborted && firebaseAuth?.currentUser?.uid === walletUid) {
        setWalletState({ uid: walletUid, value })
        setWalletError('')
      }
    } catch {
      if (!signal?.aborted && firebaseAuth?.currentUser?.uid === walletUid) {
        setWalletState(null)
        setWalletError('Your credits could not be loaded. Please try again.')
      }
    }
  }, [walletUid])
  useEffect(() => {
    setWalletState(null)
    setWalletError('')
    const controller = new AbortController()
    void refreshWallet(controller.signal)
    return () => controller.abort()
  }, [refreshWallet])

  useEffect(() => {
    if (!firebaseAuth) return
    return onIdTokenChanged(firebaseAuth, user => {
      setSession(current => ({ user, loading: false, revision: current.revision + 1 }))
    }, () => {
      setSession(current => ({ user: null, loading: false, revision: current.revision + 1 }))
    })
  }, [])

  useEffect(() => {
    setProfile(null)
    setProfileError('')
    if (!session.user) return
    const controller = new AbortController()
    void apiFetch('/me', { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Your profile could not be loaded. Please try again.')
      const value = await response.json() as Profile
      if (!controller.signal.aborted) setProfile(value)
    }).catch(() => {
      if (!controller.signal.aborted) setProfileError('Your profile could not be loaded. Please try again.')
    })
    return () => controller.abort()
  }, [session.user?.uid, session.revision])

  async function refreshUser() {
    const user = firebaseAuth?.currentUser
    if (!user) return
    await user.reload()
    await user.getIdToken(true)
    setSession(current => ({ user, loading: false, revision: current.revision + 1 }))
  }

  async function updateProfile(name: string, business: string) {
    const response = await apiFetch('/me', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, business }) })
    if (!response.ok) throw new Error('Your profile could not be saved. Please try again.')
    const value = await response.json() as Profile
    if (value.uid === firebaseAuth?.currentUser?.uid) setProfile(value)
  }

  async function logout(redirect = '/') {
    if (firebaseAuth) await signOut(firebaseAuth)
    setProfile(null)
    window.location.assign(redirect === '/signin' || redirect.startsWith('/shop/') ? redirect : '/')
  }

  const user = session.user
  return <AuthContext.Provider value={{
    user, loading: session.loading, verified: Boolean(user && (user.emailVerified || user.phoneNumber)),
    account, accountError, refreshAccount,
    generationMode,
    configured: authConfigured, profile: profile?.uid === user?.uid ? profile : null, profileError,
    wallet: walletState?.uid === user?.uid ? walletState?.value || null : null, walletError, refreshWallet,
    refreshUser, updateProfile, logout,
  }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('AuthProvider is required.')
  return context
}
