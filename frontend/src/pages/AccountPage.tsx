import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { users } from '../api/endpoints'
import type { User } from '../api/types'
import { getSession, setSession } from '../auth/session'
import { useSession } from '../auth/useSession'
import { LockIcon, MailIcon, UserIcon } from '../components/icons'
import { Button, ErrorText, Input } from '../components/ui'

function keepUser(user: User) {
  const session = getSession()
  if (session) setSession({ ...session, user: { ...user, token: null } })
}

function Saved({ show }: { show: boolean }) {
  return show ? <span className="text-sm text-emerald-300">Saved.</span> : null
}

function FormError({ error }: { error: unknown }) {
  return error ? <div className="sm:col-span-2"><ErrorText error={error} /></div> : null
}

function ProfileForm({ user }: { user: User }) {
  const [username, setUsername] = useState(user.username)
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const save = useMutation({
    mutationFn: () =>
      users.update({
        id: user.id,
        username,
        // the API keeps omitted fields, so only send names the user typed
        ...(firstName ? { first_name: firstName } : {}),
        ...(lastName ? { last_name: lastName } : {}),
      }),
    onSuccess: keepUser,
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    save.mutate()
  }
  return (
    <form onSubmit={submit} className="grid gap-x-4 gap-y-6 sm:grid-cols-2">
      <div className="sm:col-span-2">
        <Input label="Username" required value={username} onChange={(e) => setUsername(e.target.value)} />
      </div>
      <Input label="First name" placeholder="unchanged" value={firstName} onChange={(e) => setFirstName(e.target.value)} />
      <Input label="Last name" placeholder="unchanged" value={lastName} onChange={(e) => setLastName(e.target.value)} />
      <FormError error={save.error} />
      <div className="flex items-center gap-3 sm:col-span-2">
        <Button type="submit" variant="action" disabled={save.isPending}>Save</Button>
        <Saved show={save.isSuccess} />
      </div>
    </form>
  )
}

function EmailForm({ user }: { user: User }) {
  const [email, setEmail] = useState(user.email)
  const [currentPassword, setCurrentPassword] = useState('')
  const save = useMutation({
    mutationFn: () => users.changeEmail({ id: user.id, email, current_password: currentPassword }),
    onSuccess: (u) => {
      setCurrentPassword('')
      keepUser(u)
    },
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    save.mutate()
  }
  return (
    <form onSubmit={submit} className="grid gap-x-4 gap-y-6 sm:grid-cols-2">
      <Input label="New email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      <Input label="Current password" type="password" autoComplete="current-password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
      <FormError error={save.error} />
      <div className="flex items-center gap-3 sm:col-span-2">
        <Button type="submit" variant="action" disabled={save.isPending}>Change email</Button>
        <Saved show={save.isSuccess} />
      </div>
    </form>
  )
}

function PasswordForm({ user }: { user: User }) {
  const [currentPassword, setCurrentPassword] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [mismatch, setMismatch] = useState(false)
  const save = useMutation({
    mutationFn: () => users.changePassword({ id: user.id, password, current_password: currentPassword }),
    // The change bumps token_version, so this token is now invalid: log in again.
    onSuccess: () => setSession(null),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    setMismatch(password !== confirm)
    if (password === confirm) save.mutate()
  }
  return (
    <form onSubmit={submit} className="grid gap-x-4 gap-y-6 sm:grid-cols-2">
      <Input label="Current password" type="password" autoComplete="current-password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
      <Input label="New password" type="password" autoComplete="new-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
      <Input label="Confirm new password" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      <FormError error={mismatch ? 'Passwords do not match.' : save.error} />
      <p className="text-xs text-muted sm:col-span-2">You will be logged out and need to log in with the new password.</p>
      <div className="sm:col-span-2">
        <Button type="submit" variant="action" disabled={save.isPending}>Change password</Button>
      </div>
    </form>
  )
}

const SECTIONS = [
  { title: 'Profile', Icon: UserIcon, Form: ProfileForm },
  { title: 'Email', Icon: MailIcon, Form: EmailForm },
  { title: 'Password', Icon: LockIcon, Form: PasswordForm },
]

export default function AccountPage() {
  const session = useSession()
  const [active, setActive] = useState('Profile')
  if (!session) return null
  const { user } = session
  return (
    <div>
      <h1 className="text-xl font-bold">Account</h1>
      <div className="mt-5 flex flex-col items-start gap-4 md:flex-row">
        <nav aria-label="Account sections" className="flex w-full shrink-0 rounded border border-line bg-surface md:w-40 md:flex-col md:py-3.5">
          {SECTIONS.map(({ title, Icon }) => (
            <button
              key={title}
              type="button"
              aria-current={active === title}
              onClick={() => setActive(title)}
              className={`flex flex-1 items-center gap-2.5 border-b-4 px-4 py-2.5 text-sm md:border-r-4 md:border-b-0 ${
                active === title
                  ? 'border-action-hover bg-action/20 font-medium text-[#b4bcff]'
                  : 'border-transparent text-muted hover:text-ink'
              }`}
            >
              <Icon className="size-4" />
              {title}
            </button>
          ))}
        </nav>
        {/* Every form stays mounted, so switching sections keeps what was typed. */}
        <div className="w-full min-w-0 flex-1 rounded border border-line bg-surface p-5 md:p-7">
          {SECTIONS.map(({ title, Form }) => (
            <section key={title} hidden={active !== title}>
              <h2 className="mb-6 text-lg font-semibold">{title}</h2>
              <Form user={user} />
            </section>
          ))}
        </div>
      </div>
    </div>
  )
}
