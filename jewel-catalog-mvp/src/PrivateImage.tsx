import { useEffect, useState } from 'react'
import { apiFetch } from './api'

/** Loads a signed-in image as a blob; the object URL is revoked when the path changes or the view closes. */
export function usePrivateImage(path: string) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    let objectUrl = ''
    setUrl('')
    setFailed(false)
    void apiFetch(path, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Image unavailable')
      const blob = await response.blob()
      if (!blob.type.startsWith('image/')) throw new Error('Invalid image response')
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob)
      setUrl(objectUrl)
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true)
    })
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [path, retry])
  return { url, failed, setFailed, retry: () => setRetry(value => value + 1) }
}

export function PrivateImage({ path, alt }: { path: string; alt: string }) {
  const { url, failed, setFailed, retry } = usePrivateImage(path)
  if (failed) return <div className="creation-image-error" role="alert">
    <p>This image could not be loaded.</p>
    <button type="button" className="text-button" onClick={retry}>Try again</button>
  </div>
  return url ? <img src={url} alt={alt} onError={() => setFailed(true)} /> : <p role="status">Loading photo…</p>
}
