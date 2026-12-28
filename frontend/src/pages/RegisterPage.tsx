import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { users } from '../api/endpoints'
import { setSession } from '../auth/session'
import { LockIcon, MailIcon, UserIcon } from '../components/icons'
import { Button, ErrorText, PillInput } from '../components/ui'
import AuthShell from './AuthShell'

// Single-tenant for now: every sign-up joins the `default` tenant.
const TENANT_SLUG = 'default'

export default function RegisterPage() {
  const [form, setForm] = useState({ email: '', username: '', password: '', confirm: '' })
  const [mismatch, setMismatch] = useState(false)
  const navigate = useNavigate()
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }))

  const register = useMutation({
    mutationFn: () =>
      users.register({ email: form.email, username: form.username, password: form.password, tenant_slug: TENANT_SLUG }),
    onSuccess: (user) => {
      setSession({ token: user.token!, user: { ...user, token: null } })
      navigate('/', { replace: true })
    },
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    setMismatch(form.password !== form.confirm)
    if (form.password === form.confirm) register.mutate()
  }

  return (
    <AuthShell title="Create an account">
      <form onSubmit={submit} className="space-y-5">
        <PillInput label="Email" icon={<MailIcon />} type="email" autoComplete="email" required value={form.email} onChange={set('email')} />
        <PillInput label="Username" icon={<UserIcon />} autoComplete="username" required value={form.username} onChange={set('username')} />
        <PillInput label="Password" icon={<LockIcon />} type="password" autoComplete="new-password" required value={form.password} onChange={set('password')} />
        <PillInput label="Confirm password" icon={<LockIcon />} type="password" autoComplete="new-password" required value={form.confirm} onChange={set('confirm')} />
        <ErrorText error={mismatch ? 'Passwords do not match.' : register.error} />
        <Button type="submit" variant="light" className="w-full" disabled={register.isPending}>
          {register.isPending ? 'Creating account…' : 'Register'}
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-white/85">
        Have an account? <Link to="/login" className="font-semibold text-white hover:underline">Log in</Link>
      </p>
    </AuthShell>
  )
}
