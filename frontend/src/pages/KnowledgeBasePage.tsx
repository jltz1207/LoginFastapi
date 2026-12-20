import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { knowledgeBases } from '../api/endpoints'
import ChatPanel from './ChatPanel'
import DocumentsPanel from './DocumentsPanel'

export default function KnowledgeBasePage() {
  const { kbId = '' } = useParams()
  // No single-KB endpoint: take the title from the cached list.
  const list = useQuery({ queryKey: ['knowledgeBases'], queryFn: knowledgeBases.list })
  const kb = list.data?.find((k) => k.id === kbId)

  if (list.isSuccess && !kb) {
    return (
      <p className="text-sm text-slate-600">
        Knowledge base not found. <Link to="/" className="underline">Back to the list</Link>
      </p>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-sm text-slate-500">
        <Link to="/" className="hover:underline">Knowledge bases</Link>
        <span>/</span>
        <h1 className="text-xl font-bold text-slate-900">{kb?.title ?? '…'}</h1>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <DocumentsPanel kbId={kbId} />
        <ChatPanel key={kbId} kbId={kbId} />
      </div>
    </div>
  )
}
