import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Fragment, useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { chats } from '../api/endpoints'
import { streamChat } from '../api/chatStream'
import type { ChatMessage } from '../api/types'
import Answer from '../components/Answer'
import { ArrowUpIcon, StopIcon } from '../components/icons'
import StepTimeline from '../components/StepTimeline'
import { ErrorText } from '../components/ui'
import { endSteps, startStep, type Step } from './chatSteps'

const roundButton =
  'flex size-9 shrink-0 items-center justify-center rounded-full bg-white text-black hover:bg-neutral-200 disabled:cursor-not-allowed disabled:bg-control disabled:text-muted'

interface Turn {
  question: string
  answer: string
  steps: Step[]
  route: string | null
  error: string | null
}

/** Steps of the last answer, kept to show above its saved message. Lost on reload: the API does not store them. */
interface AnsweredSteps {
  messageId: string
  steps: Step[]
  route: string | null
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
  const [answered, setAnswered] = useState<AnsweredSteps | null>(null)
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
    // Kept outside React state too, because the saved answer needs them once the stream has ended.
    let steps: Step[] = []
    let route: string | null = null
    setTurn({ question: q, answer: '', steps, route, error: null })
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
              steps = startStep(steps, event.node)
              update(() => ({ steps }))
              break
            case 'route':
              route = event.route
              update(() => ({ route }))
              break
            case 'token':
              update((t) => ({ answer: t.answer + event.content }))
              break
            case 'error':
              failed = true
              update(() => ({ error: event.message }))
              break
            case 'done':
              break
          }
        },
        controller.signal,
      )
    } catch (e) {
      failed = true
      if (!controller.signal.aborted) {
        update(() => ({ error: e instanceof Error ? e.message : String(e) }))
      }
    } finally {
      steps = endSteps(steps, failed ? 'stopped' : 'done')
      update(() => ({ steps }))
      setStreaming(false)
      abortRef.current = null
    }
    // The backend has saved the turn; show it from history. Keep a failed turn on screen.
    await queryClient.invalidateQueries({ queryKey: ['messages', kbId] })
    await queryClient.invalidateQueries({ queryKey: ['knowledgeBases'] })
    if (!failed) {
      const saved = queryClient.getQueryData<ChatMessage[]>(['messages', kbId])?.at(-1)
      if (saved?.role === 'AI') setAnswered({ messageId: saved.id, steps, route })
      setTurn(null)
    }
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
              <Fragment key={m.id}>
                {answered?.messageId === m.id && <StepTimeline steps={answered.steps} route={answered.route} answering />}
                <Bubble role="ai"><Answer content={m.content} /></Bubble>
              </Fragment>
            )
          ))}
          {turn && (
            <>
              <Bubble role="user">{turn.question}</Bubble>
              <StepTimeline steps={turn.steps} route={turn.route} answering={turn.answer !== ''} />
              {streaming && turn.steps.length === 0 && <p className="px-1 text-sm text-muted">Thinking…</p>}
              {turn.answer && <Bubble role="ai"><Answer content={turn.answer} streaming={streaming} /></Bubble>}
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
