import type { User } from '../api/types'

// The session lives in localStorage so it survives reloads. Listeners let React re-render
// when the API client clears it on a 401.

const KEY = 'asistai.session'

export interface Session {
  token: string
  user: User
}

type Listener = (session: Session | null) => void
const listeners = new Set<Listener>()

function read(): Session | null {
  try {
    const raw = localStorage.getItem(KEY)
    return raw ? (JSON.parse(raw) as Session) : null
  } catch {
    return null
  }
}

let current: Session | null = read()

export function getSession(): Session | null {
  return current
}

export function getToken(): string | null {
  return current?.token ?? null
}

export function setSession(session: Session | null): void {
  current = session
  if (session) localStorage.setItem(KEY, JSON.stringify(session))
  else localStorage.removeItem(KEY)
  listeners.forEach((l) => l(session))
}

export function clearSession(): void {
  if (current) setSession(null)
}

export function subscribe(listener: Listener): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}
