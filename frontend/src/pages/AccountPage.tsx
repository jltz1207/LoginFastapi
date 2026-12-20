import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { users } from '../api/endpoints'
import type { User } from '../api/types'
import { getSession, setSession } from '../auth/session'
import { useSession } from '../auth/useSession'
import { Button, Card, ErrorText, Input } from '../components/ui'

function keepUser(user: User) {
  const session = getSession()
  if (session) setSession({ ...session, user: { ...user, token: null } })
}

function Saved({ show }: { show: boolean }) {
  return show ? <span className="text-sm text-green-700">Saved.</span> : null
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
    <Card title="Profile">
      <form onSubmit={submit} className="space-y-3">
        <Input label="Username" required value={username} onChange={(e) => setUsername(e.target.value)} />
        <Input label="First name" placeholder="unchanged" value={firstName} onChange={(e) => setFirstName(e.target.value)} />
        <Input label="Last name" placeholder="unchanged" value={lastName} onChange={(e) => setLastName(e.target.value)} />
        <ErrorText error={save.error} />
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={save.isPending}>Save</Button>
          <Saved show={save.isSuccess} />
        </div>
      </form>
    </Card>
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
    <Card title="Email">
      <form onSubmit={submit} className="space-y-3">
        <Input label="New email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input label="Current password" type="password" autoComplete="current-password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
        <ErrorText error={save.error} />
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={save.isPending}>Change email</Button>
          <Saved show={save.isSuccess} />
        </div>
      </form>
    </Card>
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
    <Card title="Password">
      <form onSubmit={submit} className="space-y-3">
        <Input label="Current password" type="password" autoComplete="current-password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
        <Input label="New password" type="password" autoComplete="new-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        <Input label="Confirm new password" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        <ErrorText error={mismatch ? 'Passwords do not match.' : save.error} />
        <p className="text-xs text-slate-500">You will be logged out and need to log in with the new password.</p>
        <Button type="submit" disabled={save.isPending}>Change password</Button>
      </form>
    </Card>
  )
}

export default function AccountPage() {
  const session = useSession()
  if (!session) return null
  const { user } = session
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Account</h1>
      <div className="grid gap-4 md:grid-cols-2">
        <ProfileForm user={user} />
        <EmailForm user={user} />
        <PasswordForm user={user} />
      </div>
    </div>
  )
}
