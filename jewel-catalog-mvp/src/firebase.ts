import { initializeApp } from 'firebase/app'
import { connectAuthEmulator, getAuth, type Auth } from 'firebase/auth'

const config = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
}

export const authConfigured = Boolean(config.apiKey && config.authDomain && config.projectId && config.appId)
export const firebaseAuth: Auth | null = authConfigured ? getAuth(initializeApp(config)) : null

export const authEmulatorMode = Boolean(import.meta.env.DEV && import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL && config.projectId?.startsWith('demo-'))
if (import.meta.env.DEV && import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL && !config.projectId?.startsWith('demo-')) {
  throw new Error('Use a demo Firebase project for local authentication tests.')
}
if (firebaseAuth && authEmulatorMode) {
  connectAuthEmulator(firebaseAuth, import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL)
  firebaseAuth.settings.appVerificationDisabledForTesting = true
}

export async function emulatorPhoneCode(phone: string): Promise<string> {
  if (!authEmulatorMode) return ''
  const response = await fetch(`${import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL}/emulator/v1/projects/${config.projectId}/verificationCodes`)
  if (!response.ok) return ''
  const data = await response.json() as { verificationCodes?: { phoneNumber: string; code: string }[] }
  return data.verificationCodes?.filter(item => item.phoneNumber === phone).at(-1)?.code || ''
}

export function configuredAuth(): Auth {
  if (!firebaseAuth) throw new Error('Account access is being configured. Please try again later.')
  return firebaseAuth
}
