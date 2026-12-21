import { clearSession } from '../auth/session'
import { useSession } from '../auth/useSession'

export default function UserMenu() {
  const session = useSession()
  return (
    <div className="flex min-w-0 items-center gap-3 text-sm text-muted">
      <span className="truncate text-ink">{session?.user.username}</span>
      <span aria-hidden="true" className="h-4 w-px shrink-0 bg-white/30" />
      <button className="shrink-0 hover:text-ink" onClick={clearSession}>Log out</button>
    </div>
  )
}
