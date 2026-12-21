import { clearSession, getToken } from '../auth/session'
import { testModeOn } from '../dev/testMode'

export const API_BASE = '/api/v1'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/** Turns a FastAPI error body ({detail: string | [{msg}]}) into one readable line. */
async function errorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json()
    const detail = body?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail.map((d) => d?.msg ?? JSON.stringify(d)).join('; ')
    }
  } catch {
    // not JSON
  }
  return `${res.status} ${res.statusText}`
}

/**
 * Throws ApiError for a non-2xx response. A 401 on an authenticated request means the
 * session is gone (expired token, or the password changed and bumped token_version), so
 * the session is cleared and the app goes back to login. 403 is a valid token without
 * permission and must not log the user out.
 */
export async function ensureOk(res: Response, authenticated: boolean): Promise<Response> {
  if (res.ok) return res
  if (res.status === 401 && authenticated) {
    clearSession()
  }
  throw new ApiError(res.status, await errorMessage(res))
}

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const token = getToken()
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const request = { ...init, headers }
  // The DEV check lets the production build drop the mock completely.
  const res =
    import.meta.env.DEV && testModeOn
      ? await (await import('../dev/mockApi')).mockFetch(path, request)
      : await fetch(`${API_BASE}${path}`, request)
  return ensureOk(res, token !== null)
}

export async function apiJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await apiFetch(path, init)
  return (await res.json()) as T
}

export function jsonBody(value: unknown): Pick<RequestInit, 'method' | 'body'> {
  return { method: 'POST', body: JSON.stringify(value) }
}
