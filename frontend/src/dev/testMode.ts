import type { Session } from '../auth/session'
import { getSession, setSession } from '../auth/session'

// Test mode answers every API call from src/dev/mockApi.ts, so the UI works without a
// backend. Development only: callers guard it with import.meta.env.DEV.

const FLAG_KEY = 'asistai.testMode'
const REAL_SESSION_KEY = 'asistai.testMode.realSession'

const TEST_SESSION: Session = {
  token: 'test-mode-token',
  user: {
    id: 'test-user',
    tenant_id: 'test-tenant',
    email: 'test@example.com',
    username: 'test-user',
    is_active: true,
    token: null,
  },
}

// Read once per page load; toggling reloads the page, which also drops cached queries.
export const testModeOn = import.meta.env.DEV && localStorage.getItem(FLAG_KEY) === '1'

export function toggleTestMode(): void {
  if (testModeOn) {
    const real = localStorage.getItem(REAL_SESSION_KEY)
    localStorage.removeItem(FLAG_KEY)
    localStorage.removeItem(REAL_SESSION_KEY)
    setSession(real ? (JSON.parse(real) as Session) : null)
  } else {
    // Keep the real login aside so that leaving test mode restores it.
    const real = getSession()
    if (real) localStorage.setItem(REAL_SESSION_KEY, JSON.stringify(real))
    localStorage.setItem(FLAG_KEY, '1')
    setSession(TEST_SESSION)
  }
  window.location.assign('/')
}
