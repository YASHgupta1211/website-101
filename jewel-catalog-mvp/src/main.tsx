import React from 'react'
import { createRoot, hydrateRoot } from 'react-dom/client'
import { GlobalErrorBoundary } from './GlobalErrorBoundary'
import { RecoveryPage } from './RecoveryPage'
import { installErrorRecovery, isRecoveryPage, redirectToSafety } from './errorRecovery'
import { contentPath } from './content/productContent'
import './styles.css'

const container = document.getElementById('root')!
const removeRecoveryHandlers = installErrorRecovery()
if (import.meta.hot) import.meta.hot.dispose(removeRecoveryHandlers)
const { pathname, search, hash } = window.location
const path = contentPath(pathname)
const legacyPath = pathname.replace(/\/+$/, '')

if (isRecoveryPage()) {
  createRoot(container).render(<RecoveryPage />)
} else if (legacyPath === '/learn' || (legacyPath === '/about' && hash === '#videos')) {
  window.location.replace('/explore/' + search + hash)
} else if (path) {
  void import('./MarketingPages').then(({ MarketingPage }) => {
    const page = <React.StrictMode><GlobalErrorBoundary><MarketingPage path={path} /></GlobalErrorBoundary></React.StrictMode>
    if (container.dataset.prerendered === path) hydrateRoot(container, page)
    else createRoot(container).render(page)
  }).catch(redirectToSafety)
} else {
  // Bootstrap errors (including Firebase configuration/module failures) need a
  // recovery route that can load without importing the failed app again.
  void Promise.all([import('./App'), import('./AuthContext')]).then(([{ default: App }, { AuthProvider }]) => {
    createRoot(container).render(<React.StrictMode><GlobalErrorBoundary><AuthProvider><App /></AuthProvider></GlobalErrorBoundary></React.StrictMode>)
  }).catch(redirectToSafety)
}
