import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { users } from '../api/endpoints'
import { setSession } from '../auth/session'
import { LockIcon, MailIcon } from '../components/icons'
import { Button, ErrorText, PillInput } from '../components/ui'
import AuthShell from './AuthShell'

export default function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/'

  const login = useMutation({
    mutationFn: () => users.login({ email, password }),
    onSuccess: (user) => {
      setSession({ token: user.token!, user: { ...user, token: null } })
      navigate(from, { replace: true })
    },
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    login.mutate()
  }

  return (
    <AuthShell title="Log in to your account">
      <form onSubmit={submit} className="space-y-5">
        <PillInput label="Email" icon={<MailIcon />} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <PillInput label="Password" icon={<LockIcon />} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        <ErrorText error={login.error} />
        <Button type="submit" variant="light" className="w-full" disabled={login.isPending}>
          {login.isPending ? 'Logging in…' : 'Log in'}
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-white/85">
        No account? <Link to="/register" className="font-semibold text-white hover:underline">Register</Link>
      </p>
    </AuthShell>
  )
}
