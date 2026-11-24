import { apiFetch, API_URL } from './api'

export type Product = { id: string; job_id: string; name: string; category: string; price: string | null; published: boolean }
export type Collection = { id: string; key: string; name: string; product_ids: string[]; published: boolean }
export type Callback = { id: string; product_id: string; product_name: string; name: string; phone: string; status: string; requested_at: number }
export type Customer = { id: string; name: string; phone: string; marketing: boolean }
export async function suiteRequest<T>(path: string, body?: unknown, method = body === undefined ? 'GET' : 'POST', signal?: AbortSignal): Promise<T> {
  const response = await apiFetch('/suite' + path, { method, signal, ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Your changes could not be saved. Please try again.')
  }
  return response.status === 204 ? undefined as T : response.json()
}
export async function publicCatalog<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(API_URL + '/suite/public/' + path, { signal, cache: 'no-store', credentials: 'omit' })
  if (!response.ok) throw new Error(response.status === 404 ? 'This shop or collection is not available.' : 'The shop could not be loaded. Please try again.')
  return response.json()
}
