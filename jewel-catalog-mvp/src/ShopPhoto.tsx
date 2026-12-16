import { useEffect, useState } from 'react'
import { apiFetch } from './api'

export function shopPhotoPath(shopId: string) {
  return `/suite/owner/shops/${encodeURIComponent(shopId)}/photo`
}

export function useOwnerShopPhoto(shopId?: string, revision = 0) {
  const [photo, setPhoto] = useState<{ shopId: string; revision: number; url: string; failed: boolean }>()
  useEffect(() => {
    if (!shopId) return
    const controller = new AbortController()
    let url = ''
    void apiFetch(shopPhotoPath(shopId), { signal: controller.signal }).then(async response => {
      if (!response.ok && response.status !== 404) throw new Error('Shop photo unavailable')
      const blob = response.ok ? await response.blob() : null
      if (controller.signal.aborted) return
      url = blob ? URL.createObjectURL(blob) : ''
      setPhoto({ shopId, revision, url, failed: false })
    }).catch(() => {
      if (!controller.signal.aborted) setPhoto({ shopId, revision, url: '', failed: true })
    })
    return () => {
      controller.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [shopId, revision])
  return photo && photo.shopId === shopId && photo.revision === revision ? photo : undefined
}

export function ShopBrandImage({ name, src }: { name: string; src?: string }) {
  const [failed, setFailed] = useState(false)
  return src && !failed
    ? <img className="shop-brand-image" src={src} alt="" onError={() => setFailed(true)} />
    : <span aria-hidden="true">{Array.from(name)[0]?.toUpperCase() || 'J'}</span>
}
