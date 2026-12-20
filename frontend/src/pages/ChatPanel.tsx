import { useQuery, useQueryClient } from '@tanstack/react-query'
import Markdown from 'react-markdown'
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { chats } from '../api/endpoints'
import { streamChat } from '../api/chatStream'
import { Button, Card, ErrorText } from '../components/ui'

// Node names come from STATUS_NODES in app/api/v1/endpoints/chats.py.
const STATUS_LABELS: Record<string, string> = {
  resolve: 'Understanding the question…',
  route: 'Choosing how to answer…',
  retrieve_docs: 'Searching documents…',
  grade_docs: 'Checking relevance…',
  rewrite_question: 'Rewriting the question…',
  web_searcher: 'Searching the web…',
  generate: 'Writing the answer…',
  finalize: 'Writing the answer…',
  global: 'Reading document summaries…',
  metadata: 'Looking up document details…',
  multi_hop: 'Answering step by step…',
  no_retrieval: 'Answering…',
  meta: 'Answering…',
}

interface Turn {
  question: string
  answer: string
  status: string | null
  route: string | null
  error: string | null
}

function Bubble({ role, children }: { role: 'user' | 'ai'; children: ReactNode }) {
  return (
    <div className={`flex ${role === 'user' ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${
          role === 'user' ? 'whitespace-pre-wrap bg-slate-900 text-white' : 'markdown border border-slate-200 bg-slate-50 text-slate-900'
        }`}
      >
        {children}
      </div>
    </div>
  )
}

export default function ChatPanel({ kbId }: { kbId: string }) {
  const queryClient = useQueryClient()
  const [question, setQuestion] = useState('')
  const [turn, setTurn] = useState<Turn | null>(null)
  const [streaming, setStreaming] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const history = useQuery({ queryKey: ['messages', kbId], queryFn: () => chats.history(kbId) })

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' })
  }, [history.data, turn])

  // stop a running answer when the user leaves the page or switches knowledge base
  useEffect(() => () => abortRef.current?.abort(), [kbId])

  const send = async () => {
    const q = question.trim()
    if (!q || streaming) return
    setQuestion('')
    setStreaming(true)
    setTurn({ question: q, answer: '', status: null, route: null, error: null })
    const controller = new AbortController()
    abortRef.current = controller
    const update = (patch: (t: Turn) => Partial<Turn>) => setTurn((t) => (t ? { ...t, ...patch(t) } : t))
    let failed = false
    try {
      await streamChat(
        { knowledge_base_id: kbId, question: q },
        (event) => {
          switch (event.type) {
            case 'status':
              update(() => ({ status: STATUS_LABELS[event.node] ?? 'Working…' }))
              break
            case 'route':
              update(() => ({ route: event.route }))
              break
            case 'token':
              update((t) => ({ answer: t.answer + event.content }))
              break
            case 'error':
              failed = true
              update(() => ({ error: event.message }))
              break
            case 'done':
              update(() => ({ status: null }))
              break
          }
        },
        controller.signal,
      )
    } catch (e) {
      failed = true
      if (!controller.signal.aborted) {
        update(() => ({ error: e instanceof Error ? e.message : String(e), status: null }))
      }
    } finally {
      setStreaming(false)
      abortRef.current = null
    }
    // The backend has saved the turn; show it from history. Keep a failed turn on screen.
    await queryClient.invalidateQueries({ queryKey: ['messages', kbId] })
    await queryClient.invalidateQueries({ queryKey: ['knowledgeBases'] })
    if (!failed) setTurn(null)
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    void send()
  }
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      void send()
    }
  }

  return (
    <Card title="Chat">
      <div className="flex h-[60vh] flex-col">
        <div className="flex-1 space-y-3 overflow-y-auto pr-1">
          {history.isPending && <p className="text-sm text-slate-500">Loading history…</p>}
          <ErrorText error={history.error} />
          {history.data?.length === 0 && !turn && (
            <p className="text-sm text-slate-500">Ask a question about the documents in this knowledge base.</p>
          )}
          {history.data?.map((m) => (
            m.role === 'USER' ? (
              <Bubble key={m.id} role="user">{m.content}</Bubble>
            ) : (
              <Bubble key={m.id} role="ai"><Markdown>{m.content}</Markdown></Bubble>
            )
          ))}
          {turn && (
            <>
              <Bubble role="user">{turn.question}</Bubble>
              {(turn.answer || turn.status || streaming) && (
                <Bubble role="ai">
                  {turn.answer ? (
                    <Markdown>{turn.answer}</Markdown>
                  ) : (
                    <span className="text-slate-500">{turn.status ?? 'Thinking…'}</span>
                  )}
                </Bubble>
              )}
              {streaming && turn.answer && turn.status && (
                <p className="text-xs text-slate-500">{turn.status}</p>
              )}
              {turn.route && <p className="text-xs text-slate-400">Route: {turn.route}</p>}
              <ErrorText error={turn.error} />
            </>
          )}
          <div ref={bottomRef} />
        </div>
        <form onSubmit={submit} className="mt-3 flex gap-2 border-t border-slate-100 pt-3">
          <textarea
            aria-label="Question"
            rows={2}
            placeholder="Ask a question… (Enter to send, Shift+Enter for a new line)"
            className="flex-1 resize-none rounded-md border border-slate-300 px-3 py-2 text-sm"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={onKeyDown}
          />
          {streaming ? (
            <Button type="button" variant="secondary" onClick={() => abortRef.current?.abort()}>Stop</Button>
          ) : (
            <Button type="submit" disabled={!question.trim()}>Send</Button>
          )}
        </form>
      </div>
    </Card>
  )
}
