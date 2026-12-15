export const RECOVERY_PATH = '/error'
const STORAGE_KEY = 'jewel-studio-recovery'
let redirecting = false

const APP_PATHS = new Set(['/', '/signin', '/studio', '/studio/requests', '/studio/failed', '/wallet', '/business', '/business/details', '/business/catalog', '/business/customers', '/business/preview', '/admin/leads', '/privacy', '/refunds', '/about', '/premium', '/explore', '/learn'])
function safePath(value: unknown): string {
  if (typeof value !== 'string' || value.length > 250) return '/'
  const normalized = value.replace(/\/+$/, '') || '/'
  if (APP_PATHS.has(normalized)) return normalized
  if (/^\/(?:learn|watch)\/[a-z0-9-]+\/$/.test(value)) return value
  return /^\/shop\/[a-z0-9-]+(?:\/(?:items|collections)\/[a-f0-9]{32})?\/?$/i.test(value) ? value : '/'
}

export function isRecoveryPage() {
  return window.location.pathname.replace(/\/+$/, '') === RECOVERY_PATH
}

export function recoveryContext(): { retryPath: string; homePath: string } {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || '{}')
    if (value && typeof value === 'object' && 'retryPath' in value) {
      const retryPath = safePath(value.retryPath)
      const shop = retryPath.match(/^\/shop\/([a-z0-9-]+)/i)
      return { retryPath, homePath: shop ? `/shop/${shop[1]}/` : '/' }
    }
  } catch { /* Recovery must work with unavailable or malformed browser storage. */ }
  return { retryPath: '/', homePath: '/' }
}

export function redirectToSafety() {
  if (redirecting || isRecoveryPage()) return
  redirecting = true
  try {
    // Keep only an allowlisted pathname, never tokens, error messages or query strings.
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ retryPath: safePath(window.location.pathname) }))
  } catch { /* A home link remains available if session storage is blocked. */ }
  window.location.replace(RECOVERY_PATH)
}

function isAbort(reason: unknown) {
  return Boolean(reason && typeof reason === 'object' && 'name' in reason && reason.name === 'AbortError')
}

export function installErrorRecovery() {
  const onError = (event: ErrorEvent) => { if (!isAbort(event.error)) redirectToSafety() }
  const onRejection = (event: PromiseRejectionEvent) => { if (!isAbort(event.reason)) redirectToSafety() }
  const onPreload = (event: Event) => { event.preventDefault(); redirectToSafety() }
  window.addEventListener('error', onError)
  window.addEventListener('unhandledrejection', onRejection)
  window.addEventListener('vite:preloadError', onPreload)
  return () => {
    window.removeEventListener('error', onError)
    window.removeEventListener('unhandledrejection', onRejection)
    window.removeEventListener('vite:preloadError', onPreload)
  }
}
