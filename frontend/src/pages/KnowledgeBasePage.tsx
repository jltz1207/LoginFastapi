import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { knowledgeBases } from '../api/endpoints'
import UserMenu from '../components/UserMenu'
import ChatPanel from './ChatPanel'
import DocumentsPanel from './DocumentsPanel'

export default function KnowledgeBasePage() {
  const { kbId = '' } = useParams()
  // No single-KB endpoint: take the title from the cached list.
  const list = useQuery({ queryKey: ['knowledgeBases'], queryFn: knowledgeBases.list })
  const kb = list.data?.find((k) => k.id === kbId)

  const missing = list.isSuccess && !kb

  return (
    <div className="flex min-h-dvh flex-col bg-workspace lg:h-dvh">
      <header className="flex min-h-12 shrink-0 items-center justify-between gap-x-6 gap-y-1 px-4 max-sm:flex-wrap max-sm:py-2">
        <div className="flex min-w-0 items-center gap-2 text-sm text-muted">
          <Link to="/" className="shrink-0 hover:text-ink">Knowledge bases</Link>
          {!missing && (
            <>
              <span>/</span>
              <h1 className="truncate text-xl text-ink">{kb?.title ?? '…'}</h1>
            </>
          )}
        </div>
        <div className="flex min-w-0 items-center gap-4">
          <Link to="/account" className="text-sm text-muted hover:text-ink">Account</Link>
          <UserMenu />
        </div>
      </header>
      {missing ? (
        <p className="p-4 text-sm text-muted">
          Knowledge base not found. <Link to="/" className="underline">Back to the list</Link>
        </p>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col gap-2 pt-2 lg:flex-row lg:gap-0">
          <DocumentsPanel key={`documents-${kbId}`} kbId={kbId} />
          <ChatPanel key={`chat-${kbId}`} kbId={kbId} />
        </div>
      )}
    </div>
  )
}
