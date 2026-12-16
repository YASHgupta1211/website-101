import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { onIdTokenChanged, signInAnonymously, signOut, type User } from 'firebase/auth'
import { apiFetch, API_URL } from './api'
import { firebaseAuth, authConfigured, authEmulatorMode, localAutoSignIn, localTestGuest, pauseLocalAutoSignIn, pilotEmailOnly, sharedDemoMode, signInLocalDevAccount } from './firebase'

export type ProfileFields = { name: string; business: string; city: string; studio_role: string }
export type Profile = ProfileFields & {
  uid: string; email: string; phone: string; email_verified: boolean; phone_verified: boolean
  profile_saved?: boolean
  onboarding_rewards_available: boolean; phone_verification_available: boolean; completion: number; avatar_version: string | null
}

function preserveSavedProfile(current: Profile | null, incoming: Profile): Profile {
  if (incoming.profile_saved === undefined && current?.uid === incoming.uid && current.profile_saved) {
    return { ...incoming, profile_saved: true }
  }
  return incoming
}

export type Wallet = { balance: number; welcome_credits: number; welcome_claimed: boolean; entries: { amount: number; kind: string; job_id: string | null; created_at: number }[] }
export type ShopDetails = { description: string; address: string; opening_hours: string; contact_phone: string }
export type GoldRates = { rate_22k: string | null; rate_24k: string | null; date: string; updated_at: number }
export type Shop = { id: string; name: string; slug: string; colour: string; published: boolean; details?: Partial<ShopDetails>; gold_rates?: GoldRates | null }
export type Account = { shop: Shop | null; studio_access: boolean; catalog_access: boolean; legacy_owner: boolean; admin: boolean; premium_expires_at: number | null
  premium_mode?: 'off' | 'mock'; subscription_until?: number | null }
export function needsSubscription(account: Account | null) {
  return Boolean(account && account.premium_mode && account.premium_mode !== 'off' && !((account.subscription_until ?? 0) > Date.now() / 1000))
}
export function hasPremium(account: Account | null) {
  return (account?.premium_expires_at ?? 0) > Date.now() / 1000
}
type AuthState = {
  generationMode: 'mock' | 'real' | null
  creativeWishesAvailable: boolean
  whiteBackgroundAvailable: boolean
  account: Account | null; accountError: string; refreshAccount: () => Promise<void>
  user: User | null; loading: boolean; verified: boolean; configured: boolean
  profile: Profile | null; profileError: string
  wallet: Wallet | null; walletError: string; refreshWallet: () => Promise<void>; remainingProfileCredits: number
  refreshUser: () => Promise<void>
  updateProfile: (fields: ProfileFields) => Promise<void>
  updateAvatar: (file: File | null) => Promise<void>
  logout: (redirect?: string) => Promise<void>
}
let guestSignIn: Promise<unknown> | undefined
let localSignInTried = false

function hasVerifiedAccess(user: User) {
  if (pilotEmailOnly) return Boolean(user.emailVerified && user.email)
  return Boolean(user.emailVerified || user.phoneNumber || (localTestGuest && user.isAnonymous)
    || (sharedDemoMode && user.uid.startsWith('demo-preview-')))
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<{ user: User | null; loading: boolean; revision: number }>({ user: null, loading: authConfigured, revision: 0 })
  const [profile, setProfile] = useState<Profile | null>(null)
  const [profileError, setProfileError] = useState('')
  const [generationSettings, setGenerationSettings] = useState<{
    mode: 'mock' | 'real'; creative_wishes?: boolean; white_background_shot?: boolean
  } | null>(null)
  const generationMode = generationSettings?.mode ?? null
  useEffect(() => {
    const controller = new AbortController()
    void fetch(API_URL + '/generation-settings', { signal: controller.signal, cache: 'no-store', credentials: 'omit' }).then(async response => {
      if (!response.ok) return
      const value = await response.json() as NonNullable<typeof generationSettings>
      if (!controller.signal.aborted && (value.mode === 'mock' || value.mode === 'real')) {
        setGenerationSettings(value)
      }
    }).catch(() => { /* Unknown mode must not be advertised as free. */ })
    return () => controller.abort()
  }, [])
  const [walletState, setWalletState] = useState<{ uid: string; value: Wallet; remainingProfileCredits: number } | null>(null)
  const [walletError, setWalletError] = useState('')
  const walletRequest = useRef(0)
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
    setAccountError('')
    if (!accountUid) setAccountState(null)
    const controller = new AbortController()
    void refreshAccount(controller.signal)
    return () => controller.abort()
  }, [accountUid, refreshAccount, session.revision])
  const account = accountState?.uid === session.user?.uid ? accountState?.value || null : null
  const walletUid = account?.studio_access && session.user && hasVerifiedAccess(session.user) ? session.user.uid : ''
  // Phone sign-ins can hold WhatsApp welcome credits; the server decides (403 means not eligible).
  const welcomeEligible = Boolean((session.user?.emailVerified || session.user?.phoneNumber) && !localTestGuest && !sharedDemoMode)
  const refreshWallet = useCallback(async (signal?: AbortSignal) => {
    if (!walletUid) return
    const request = ++walletRequest.current
    const isCurrent = () => !signal?.aborted && walletRequest.current === request && firebaseAuth?.currentUser?.uid === walletUid
    let remainingProfileCredits: number | undefined
    let claimError = ''
    if (welcomeEligible) {
      try {
        const claim = await apiFetch('/wallet/onboarding', { method: 'POST', signal })
        if (claim.ok) {
          remainingProfileCredits = (await claim.json() as { profile_credits_remaining?: number }).profile_credits_remaining
        } else if (claim.status !== 403) {
          throw new Error('Welcome credits unavailable')
        }
      } catch {
        claimError = 'Welcome credits could not be checked. Try again.'
      }
    }

    if (!isCurrent()) return
    try {
      const response = await apiFetch('/wallet', { signal })
      if (!response.ok) throw new Error('Wallet unavailable')
      const balance = await response.json() as Wallet
      if (!isCurrent()) return
      setWalletState(current => ({
        uid: walletUid,
        value: balance,
        remainingProfileCredits: remainingProfileCredits ?? (current?.uid === walletUid ? current.remainingProfileCredits : 0),
      }))
      setWalletError(claimError)
    } catch {
      if (isCurrent()) setWalletError('Your credits could not be refreshed. Please try again.')
    }
  }, [walletUid, welcomeEligible])
  useEffect(() => {
    setWalletError('')
    if (!walletUid) { setWalletState(null); return }
    const controller = new AbortController()
    void refreshWallet(controller.signal)
    function refreshOnReturn() {
      if (document.visibilityState === 'visible') void refreshWallet(controller.signal)
    }
    document.addEventListener('visibilitychange', refreshOnReturn)
    return () => {
      controller.abort()
      document.removeEventListener('visibilitychange', refreshOnReturn)
    }
  }, [refreshWallet, session.revision, walletUid])

  useEffect(() => {
    if (!firebaseAuth) return
    const auth = firebaseAuth
    let active = true
    const stop = onIdTokenChanged(auth, user => {
      if (localTestGuest && !user?.isAnonymous) {
        guestSignIn ??= signInAnonymously(auth).finally(() => { guestSignIn = undefined })
        void guestSignIn.catch(() => {
          if (active) setSession(current => ({ user: null, loading: false, revision: current.revision + 1 }))
        })
        return
      }
      if (authEmulatorMode && !localTestGuest && user?.isAnonymous) {
        void signOut(auth).catch(() => {
          if (active) setSession(current => ({ user: null, loading: false, revision: current.revision + 1 }))
        })
        return
      }
      if (localAutoSignIn && !user && !localSignInTried) {
        // Development only: sign into the seeded local test account instead of showing the sign-in screen.
        localSignInTried = true
        void signInLocalDevAccount().then(signedIn => {
          if (!signedIn && active) setSession(current => ({ user: null, loading: false, revision: current.revision + 1 }))
        }, () => {
          if (active) setSession(current => ({ user: null, loading: false, revision: current.revision + 1 }))
        })
        return
      }
      if (user) pauseLocalAutoSignIn(false)
      setSession(current => ({ user, loading: false, revision: current.revision + 1 }))
    }, () => {
      setSession(current => ({ user: null, loading: false, revision: current.revision + 1 }))
    })
    return () => { active = false; stop() }
  }, [])

  useEffect(() => {
    setProfileError('')
    if (!session.user) { setProfile(null); return }
    const controller = new AbortController()
    void apiFetch('/me', { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Your profile could not be loaded. Please try again.')
      const value = await response.json() as Profile
      if (!controller.signal.aborted) setProfile(current => preserveSavedProfile(current, value))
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

  async function updateProfile(fields: ProfileFields) {
    const response = await apiFetch('/me', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(fields) })
    if (!response.ok) throw new Error('Your profile could not be saved. Please try again.')
    const value = await response.json() as Profile
    if (value.uid === firebaseAuth?.currentUser?.uid) {
      setProfile({ ...value, profile_saved: value.profile_saved ?? true })
      void refreshWallet()
    }
  }

  async function updateAvatar(file: File | null) {
    const body = file ? new FormData() : undefined
    if (body && file) body.set('image', file)
    const response = await apiFetch('/me/avatar', { method: file ? 'PUT' : 'DELETE', body })
    if (!response.ok) {
      const failure = await response.json().catch(() => null)
      throw new Error(typeof failure?.detail === 'string' ? failure.detail : 'Your profile picture could not be updated.')
    }
    const value = await response.json() as Profile
    if (value.uid === firebaseAuth?.currentUser?.uid) setProfile(current => preserveSavedProfile(current, value))
  }

  async function logout(redirect = '/') {
    pauseLocalAutoSignIn(true)
    if (firebaseAuth) await signOut(firebaseAuth)
    setProfile(null)
    window.location.assign(redirect === '/signin' || redirect === '/business/subscribe' || redirect.startsWith('/shop/') ? redirect : '/')
  }

  const user = session.user
  return <AuthContext.Provider value={{
    user, loading: session.loading, verified: Boolean(user && hasVerifiedAccess(user)),
    account, accountError, refreshAccount,
    generationMode, creativeWishesAvailable: generationSettings?.creative_wishes === true,
    whiteBackgroundAvailable: generationSettings?.white_background_shot === true,
    configured: authConfigured, profile: profile?.uid === user?.uid ? profile : null, profileError,
    wallet: walletState?.uid === user?.uid ? walletState?.value || null : null, walletError, refreshWallet,
    remainingProfileCredits: walletState?.uid === user?.uid ? walletState?.remainingProfileCredits ?? 0 : 0,
    refreshUser, updateProfile, updateAvatar, logout,
  }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('AuthProvider is required.')
  return context
}
