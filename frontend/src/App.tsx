import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect, type ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router'
import { ApiError } from './api/client'
import { subscribe } from './auth/session'
import { useSession } from './auth/useSession'
import Layout from './components/Layout'
import { Toaster } from './components/shadcn/sonner'
import TestModeButton from './dev/TestModeButton'
import AccountPage from './pages/AccountPage'
import KnowledgeBasePage from './pages/KnowledgeBasePage'
import KnowledgeBasesPage from './pages/KnowledgeBasesPage'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // A 4xx will not change on retry (401 also logs out); retry only network / 5xx errors.
      retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
      refetchOnWindowFocus: false,
    },
  },
})

function RequireAuth({ children }: { children: ReactNode }) {
  const session = useSession()
  const location = useLocation()
  if (!session) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return children
}

function PublicOnly({ children }: { children: ReactNode }) {
  return useSession() ? <Navigate to="/" replace /> : children
}

export default function App() {
  // Cached data belongs to the user who fetched it: drop it whenever the session ends.
  useEffect(() => subscribe((session) => !session && queryClient.clear()), [])

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<PublicOnly><LoginPage /></PublicOnly>} />
          <Route path="/register" element={<PublicOnly><RegisterPage /></PublicOnly>} />
          <Route element={<RequireAuth><Layout /></RequireAuth>}>
            <Route index element={<KnowledgeBasesPage />} />
            <Route path="kb/:kbId" element={<KnowledgeBasePage />} />
            <Route path="account" element={<AccountPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster />
      {import.meta.env.DEV && <TestModeButton />}
    </QueryClientProvider>
  )
}
