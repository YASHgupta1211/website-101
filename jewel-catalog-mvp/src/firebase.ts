import { initializeApp } from 'firebase/app'
import { connectAuthEmulator, getAuth, sendSignInLinkToEmail, signInWithEmailLink, type Auth } from 'firebase/auth'

const config = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
}
export const sharedDemoMode = import.meta.env.VITE_SHARED_DEMO === 'true'
export const pilotEmailOnly = import.meta.env.VITE_PILOT_EMAIL_ONLY === 'true'

export const authConfigured = Boolean(config.apiKey && config.authDomain && config.projectId && config.appId)
export const firebaseAuth: Auth | null = authConfigured ? getAuth(initializeApp(config)) : null

export const authEmulatorMode = Boolean(import.meta.env.DEV && import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL && config.projectId?.startsWith('demo-'))
export const localTestGuest = authEmulatorMode && config.projectId === 'demo-jewel-free-test' && import.meta.env.VITE_LOCAL_TEST_GUEST === 'true'
export const localTestSample = authEmulatorMode && config.projectId === 'demo-jewel-free-test' && import.meta.env.VITE_LOCAL_TEST_SAMPLE === 'true'
export const studioOnlyPreview = authEmulatorMode && import.meta.env.VITE_STUDIO_ONLY_PREVIEW === 'true'
export const TEST_EMAIL = 'studio@example.invalid'
export const TEST_PHONE = '+16505550123'
if (import.meta.env.DEV && import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL && !config.projectId?.startsWith('demo-')) {
  throw new Error('Use a demo Firebase project for local authentication tests.')
}
if (firebaseAuth && authEmulatorMode) {
  connectAuthEmulator(firebaseAuth, import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL, { disableWarnings: true })
  firebaseAuth.settings.appVerificationDisabledForTesting = true
}

export async function emulatorPhoneCode(phone: string): Promise<string> {
  if (!authEmulatorMode) return ''
  const response = await fetch(`${import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL}/emulator/v1/projects/${config.projectId}/verificationCodes`)
  if (!response.ok) return ''
  const data = await response.json() as { verificationCodes?: { phoneNumber: string; code: string }[] }
  return data.verificationCodes?.filter(item => item.phoneNumber === phone).at(-1)?.code || ''
}

export async function emulatorEmailCode(email: string, requestType: 'EMAIL_SIGNIN' | 'VERIFY_EMAIL'): Promise<string> {
  if (!authEmulatorMode) return ''
  const response = await fetch(`${import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL}/emulator/v1/projects/${config.projectId}/oobCodes`)
  if (!response.ok) return ''
  const data = await response.json() as { oobCodes?: { email: string; requestType: string; oobCode: string }[] }
  return data.oobCodes?.filter(item => item.email.toLowerCase() === email.toLowerCase() && item.requestType === requestType).at(-1)?.oobCode || ''
}

export async function emulatorEmailLink(email: string): Promise<string> {
  const code = await emulatorEmailCode(email, 'EMAIL_SIGNIN')
  if (!code) return ''
  const url = new URL('/signin', window.location.origin)
  url.search = new URLSearchParams({ mode: 'signIn', apiKey: config.apiKey, oobCode: code }).toString()
  return url.toString()
}

// Development only: free_test.py seeds this fictional emulator account and the site signs into it,
// so local testing skips the sign-in screen. Production builds replace import.meta.env.DEV with
// false, so this whole block is removed from them.
export const localAutoSignIn = import.meta.env.DEV && authEmulatorMode && config.projectId === 'demo-jewel-free-test'
  && !localTestGuest && import.meta.env.VITE_LOCAL_AUTO_SIGNIN === 'true'
const pausedKey = 'jewel-local-auto-signin-paused'

// After a deliberate sign-out, stay signed out in this tab so the sign-in screen can still be tested.
export function pauseLocalAutoSignIn(paused: boolean) {
  if (!import.meta.env.DEV || !localAutoSignIn) return
  if (paused) sessionStorage.setItem(pausedKey, '1')
  else sessionStorage.removeItem(pausedKey)
}

export async function signInLocalDevAccount(): Promise<boolean> {
  if (!import.meta.env.DEV || !localAutoSignIn || !firebaseAuth || sessionStorage.getItem(pausedKey)) return false
  // Keep in step with DEV_EMAIL in scripts/free_test.py.
  const email = 'dev-owner@example.invalid'
  await sendSignInLinkToEmail(firebaseAuth, email, { url: window.location.origin + '/signin', handleCodeInApp: true })
  const link = await emulatorEmailLink(email)
  if (!link) return false
  await signInWithEmailLink(firebaseAuth, email, link)
  return true
}

export function configuredAuth(): Auth {
  if (!firebaseAuth) throw new Error('Account access is being configured. Please try again later.')
  return firebaseAuth
}
