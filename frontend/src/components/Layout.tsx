import { NavLink, Outlet } from 'react-router'
import { clearSession } from '../auth/session'
import { useSession } from '../auth/useSession'

export default function Layout() {
  const session = useSession()
  const link = ({ isActive }: { isActive: boolean }) =>
    `text-sm ${isActive ? 'font-semibold text-slate-900' : 'text-slate-600 hover:text-slate-900'}`
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-3">
          <NavLink to="/" className="font-bold">AsistAI</NavLink>
          <nav className="flex gap-4">
            <NavLink to="/" end className={link}>Knowledge bases</NavLink>
            <NavLink to="/account" className={link}>Account</NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm text-slate-600">
            <span>{session?.user.username}</span>
            <button className="hover:text-slate-900" onClick={clearSession}>Log out</button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  )
}
