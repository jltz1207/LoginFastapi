import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { knowledgeBases } from '../api/endpoints'
import { Button, Card, ErrorText } from '../components/ui'

export default function KnowledgeBasesPage() {
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const list = useQuery({ queryKey: ['knowledgeBases'], queryFn: knowledgeBases.list })

  const create = useMutation({
    mutationFn: () => knowledgeBases.create(title.trim()),
    onSuccess: () => {
      setTitle('')
      return queryClient.invalidateQueries({ queryKey: ['knowledgeBases'] })
    },
  })
  const remove = useMutation({
    mutationFn: knowledgeBases.remove,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['knowledgeBases'] }),
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (title.trim()) create.mutate()
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Knowledge bases</h1>

      <Card title="New knowledge base">
        <form onSubmit={submit} className="flex gap-2">
          <input
            aria-label="Knowledge base title"
            placeholder="Title"
            className="flex-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
          <Button type="submit" disabled={!title.trim() || create.isPending}>Create</Button>
        </form>
        <div className="mt-2"><ErrorText error={create.error} /></div>
      </Card>

      <Card title="Your knowledge bases">
        {list.isPending && <p className="text-sm text-slate-500">Loading…</p>}
        <ErrorText error={list.error ?? remove.error} />
        {list.data?.length === 0 && <p className="text-sm text-slate-500">No knowledge bases yet.</p>}
        <ul className="divide-y divide-slate-100">
          {list.data?.map((kb) => (
            <li key={kb.id} className="flex items-center gap-3 py-2">
              <Link to={`/kb/${kb.id}`} className="flex-1 font-medium hover:underline">{kb.title}</Link>
              <span className="text-xs text-slate-500">
                {kb.last_message_at ? `Last message ${new Date(kb.last_message_at).toLocaleString()}` : 'No messages'}
              </span>
              <Button
                variant="danger"
                disabled={remove.isPending}
                onClick={() => {
                  if (confirm(`Delete "${kb.title}" with all its documents and chat history?`)) remove.mutate(kb.id)
                }}
              >
                Delete
              </Button>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}
