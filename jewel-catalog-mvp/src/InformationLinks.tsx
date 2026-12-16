export const informationLinks = {
  about: { label: 'About Us', href: '/about/' },
  explore: { label: 'Explore', href: '/explore/' },
  privacy: { label: 'Privacy Policy', href: '/privacy' },
  refunds: { label: 'Refund Policy', href: '/refunds' },
}

export function FooterInformationLinks() {
  const { explore, about, privacy, refunds } = informationLinks
  return <nav className="footer-information-links" aria-label="Site information">
    {[explore, about, privacy, refunds].map(({ href, label }) => <a key={href} href={href}>{label}</a>)}
  </nav>
}
