import { NavLink, Outlet, useMatch } from 'react-router'
import { FolderIcon, UserIcon } from './icons'
import UserMenu from './UserMenu'

const navLink = ({ isActive }: { isActive: boolean }) =>
  `flex items-center gap-2.5 border-b-2 px-4 py-3 text-[13px] whitespace-nowrap md:my-0.5 md:border-r-2 md:border-b-0 ${
    isActive ? 'border-accent font-semibold text-ink' : 'border-transparent text-muted hover:text-ink'
  }`

export default function Layout() {
  // One knowledge base fills the whole window and brings its own header.
  const workspace = useMatch('/kb/:kbId')
  if (workspace) return <Outlet />

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex h-11 items-center justify-between gap-6 bg-topbar px-4 md:px-6">
        <NavLink to="/" className="text-xl font-bold tracking-tight">
          Asist<span className="text-accent italic">AI</span>
        </NavLink>
        <UserMenu />
      </header>
      <div className="flex flex-1 flex-col md:flex-row">
        <nav className="flex shrink-0 border-b border-line bg-surface md:w-[168px] md:flex-col md:border-r md:border-b-0 md:py-3">
          <NavLink to="/" end className={navLink}><FolderIcon className="size-4" />Knowledge bases</NavLink>
          <NavLink to="/account" className={navLink}><UserIcon className="size-4" />Account</NavLink>
        </nav>
        <main className="min-w-0 flex-1 px-4 py-6 md:pr-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
