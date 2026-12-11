const publicNumber = (import.meta.env.VITE_SUPPORT_WHATSAPP || '').trim()
const supportEmail = (import.meta.env.VITE_SUPPORT_EMAIL || '').trim()
const supportHours = (import.meta.env.VITE_SUPPORT_HOURS || '').trim()
const businessName = (import.meta.env.VITE_BUSINESS_NAME || '').trim()
const businessAddress = (import.meta.env.VITE_BUSINESS_ADDRESS || '').trim()
const whatsapp = /^\+[1-9][0-9]{7,14}$/.test(publicNumber) ? `https://wa.me/${publicNumber.slice(1)}` : ''
const email = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/.test(supportEmail) ? `mailto:${supportEmail}` : ''

export const hasSupportContact = Boolean(whatsapp || email)

export function SupportLinks({ details = false }: { details?: boolean }) {
  if (!hasSupportContact) return null
  return <>
    {whatsapp && <a href={whatsapp} target="_blank" rel="noopener noreferrer">WhatsApp support{details && ` (${publicNumber})`}</a>}
    {email && <a href={email}>{details ? supportEmail : 'Email support'}</a>}
    {details && supportHours && <span>{supportHours}</span>}
  </>
}

export function PurchasePolicy() {
  return <article className="privacy-page">
    <h1>Terms, refunds and support</h1>
    {businessName && <p>{businessName}{businessAddress && ` · ${businessAddress}`}</p>}
    <h2>Buying credits</h2>
    <p>Credit packs are one-time purchases in INR. We show the total before you pay. One credit pays for one completed image. Credits are for use in Jewel Studio.</p>
    <h2>If an image request fails</h2>
    <p>When a request fails, any credit reserved for that image returns to your wallet. A returned credit can be used to try again.</p>
    <h2>Payment and service problems</h2>
    <p>Contact support for a duplicate charge, a paid pack that has not arrived, or a service problem. Include the purchase reference from your wallet. We check the payment and restore missing credits where possible. Eligible refunds go to the original payment method and appear in your wallet when confirmed.</p>
    <p>Change-of-mind refunds are outside this policy. Your applicable consumer rights still apply. Please keep your purchase receipt and allow your payment provider time to post an approved refund.</p>
    <h2>Contact and account deletion</h2>
    <p>Contact support to report a problem or request deletion of your account. Share only your job or purchase reference when needed. Keep passwords, verification codes and card details private.</p>
    <div className="suite-actions"><SupportLinks details /></div>
    <a className="hero-link" href="/privacy">Privacy and photos</a>
  </article>
}
