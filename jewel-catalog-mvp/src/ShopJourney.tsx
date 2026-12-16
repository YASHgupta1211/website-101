import { hasPremium, type Account } from './AuthContext'
import { premiumJourney } from './premiumJourney'
import { shopPreviewUrl } from './shopLinks'

type Props = { account: Account | null; current: number; productCount?: number }

// Which steps are finished, worked out from what the account already has.
function finishedSteps(account: Account | null, productCount?: number) {
  const shop = account?.shop
  const premium = hasPremium(account) || (account?.subscription_until ?? 0) > Date.now() / 1000
  const live = Boolean(shop?.published && hasPremium(account))
  const photos = productCount === undefined ? live : productCount > 0
  return [premium, Boolean(shop), photos, live, live, false]
}

export function ShopJourney({ account, current, productCount }: Props) {
  const done = finishedSteps(account, productCount)
  const shop = Boolean(account?.shop)
  const links = ['/business/subscribe', shop ? '/business/details' : '/business', '/business/catalog', shopPreviewUrl(), '/business', '/business#share']
  return <nav className="shop-progress" aria-label="Shop setup steps">
    <ol>
      {premiumJourney.map((step, index) => {
        const reachable = index < 2 || shop
        const state = index === current ? 'current' : done[index] ? 'done' : 'todo'
        const content = <>
          <span className="shop-progress-mark" aria-hidden="true">{state === 'done' ? '✓' : index + 1}</span>
          <span className="shop-progress-label">{step.label}</span>
          <span className="sr-only">{state === 'done' ? ' (done)' : state === 'current' ? ' (you are here)' : ''}</span>
        </>
        return <li key={step.label} className={`is-${state}`} aria-current={index === current ? 'step' : undefined}>
          {reachable && index !== current ? <a href={links[index]}>{content}</a> : <span className="shop-progress-item">{content}</span>}
        </li>
      })}
    </ol>
  </nav>
}
