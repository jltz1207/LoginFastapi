import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { chats } from '../api/endpoints'
import { streamChat } from '../api/chatStream'
import Answer from '../components/Answer'
import { ArrowUpIcon, StopIcon } from '../components/icons'
import { ErrorText } from '../components/ui'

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

const roundButton =
  'flex size-9 shrink-0 items-center justify-center rounded-full bg-white text-black hover:bg-neutral-200 disabled:cursor-not-allowed disabled:bg-control disabled:text-muted'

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
        className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm break-words ${
          role === 'user' ? 'whitespace-pre-wrap bg-[#3a3a42] text-white' : 'markdown bg-panel text-ink'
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
    <section className="flex h-[80dvh] min-w-0 flex-col lg:h-auto lg:min-h-0 lg:flex-1">
      <h2 className="px-7 pt-6 pb-2 text-ink">Chat</h2>
      {/* relative: keeps absolutely positioned content (sr-only text) inside this scroll area */}
      <div className="relative min-h-0 flex-1 overflow-y-auto px-4">
        <div className="mx-auto max-w-[48rem] space-y-4 py-2">
          {history.isPending && <p className="text-sm text-muted">Loading history…</p>}
          <ErrorText error={history.error} />
          {history.data?.length === 0 && !turn && (
            <p className="pt-[18vh] text-2xl font-light text-ink/80">Ask a question about the documents in this knowledge base.</p>
          )}
          {history.data?.map((m) => (
            m.role === 'USER' ? (
              <Bubble key={m.id} role="user">{m.content}</Bubble>
            ) : (
              <Bubble key={m.id} role="ai"><Answer content={m.content} /></Bubble>
            )
          ))}
          {turn && (
            <>
              <Bubble role="user">{turn.question}</Bubble>
              {(turn.answer || turn.status || streaming) && (
                <Bubble role="ai">
                  {turn.answer ? (
                    <Answer content={turn.answer} streaming={streaming} />
                  ) : (
                    <span className="text-muted">{turn.status ?? 'Thinking…'}</span>
                  )}
                </Bubble>
              )}
              {streaming && turn.answer && turn.status && (
                <p className="text-xs text-muted">{turn.status}</p>
              )}
              {turn.route && <p className="text-xs text-muted">Route: {turn.route}</p>}
              <ErrorText error={turn.error} />
            </>
          )}
          <div ref={bottomRef} />
        </div>
      </div>
      {/* Extra bottom space between lg and xl keeps the bar clear of the Test mode button. */}
      <div className="px-4 py-3 lg:max-xl:pb-16">
        <form
          onSubmit={submit}
          className="mx-auto flex max-w-[40rem] items-center gap-3 rounded-[2rem] bg-panel py-2.5 pr-3 pl-6 focus-within:ring-1 focus-within:ring-white/30"
        >
          <textarea
            aria-label="Question"
            rows={2}
            placeholder="Ask a question… (Enter to send, Shift+Enter for a new line)"
            className="min-w-0 flex-1 resize-none bg-transparent text-sm text-ink outline-none placeholder:text-muted"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={onKeyDown}
          />
          {streaming ? (
            <button type="button" aria-label="Stop" title="Stop" className={roundButton} onClick={() => abortRef.current?.abort()}>
              <StopIcon />
            </button>
          ) : (
            <button type="submit" aria-label="Send" title="Send" className={roundButton} disabled={!question.trim()}>
              <ArrowUpIcon />
            </button>
          )}
        </form>
      </div>
    </section>
  )
}
