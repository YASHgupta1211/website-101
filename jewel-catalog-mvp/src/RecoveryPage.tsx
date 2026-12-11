import { recoveryContext } from './errorRecovery'
import { FooterInformationLinks } from './InformationLinks'

// Keep this page independent of Firebase, API calls, account state and site chrome.
export function RecoveryPage() {
  const { retryPath, homePath } = recoveryContext()
  return <main className="recovery-page">
    <a className="brand" href={homePath}>jewel<span className="brand-light">studio</span></a>
    <section className="recovery-card" aria-labelledby="recovery-title">
      <span className="recovery-symbol" aria-hidden="true">✧</span>
      <p className="eyebrow">LET'S GET YOU BACK</p>
      <h1 id="recovery-title">Something went wrong.</h1>
      <p>We could not display that page. Try opening it again, or return home to continue.</p>
      <p className="field-help">Unsaved changes may need to be entered again.</p>
      {retryPath === '/studio' && <p className="recovery-request-note">If you started an image request, check Recent creations when you return before submitting another.</p>}
      <div className="suite-actions"><a className="hero-cta" href={retryPath}>Try again</a><a className="hero-link" href={homePath}>{homePath === '/' ? 'Return home' : 'Return to the shop'}</a></div>
    </section>
    <footer className="footer"><FooterInformationLinks /></footer>
  </main>
}
