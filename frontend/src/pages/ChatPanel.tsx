import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Fragment, useEffect, useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { chats, documents } from '../api/endpoints'
import { streamChat } from '../api/chatStream'
import type { ChatMessage } from '../api/types'
import Answer from '../components/Answer'
import { ArrowDownIcon, ArrowUpIcon, StopIcon } from '../components/icons'
import { Skeleton, SkeletonArea } from '../components/shadcn/skeleton'
import Sources from '../components/Sources'
import StepTimeline from '../components/StepTimeline'
import { ErrorText } from '../components/ui'
import { endSteps, startStep, type Step } from './chatSteps'
import { useStickToBottom } from './useStickToBottom'

const SUGGESTIONS = [
  'Summarize the documents in this knowledge base.',
  'What are the most important points in these documents?',
  'Which documents have been uploaded?',
  'What can you help me with?',
]

const roundButton =
  'flex size-9 shrink-0 items-center justify-center rounded-full bg-white text-black hover:bg-neutral-200 disabled:cursor-not-allowed disabled:bg-control disabled:text-muted'

interface Turn {
  /** Tells this turn from a newer one that has replaced it. */
  id: symbol
  /**
   * Last saved message before this turn. The backend also saves the question of a failed turn, so later
   * messages are hidden while the turn is on screen. null: not known, hide nothing.
   */
  afterSequence: number | null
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
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const { scrollerRef, following, onScroll, keepPosition, scrollToBottom } = useStickToBottom<HTMLDivElement>()
  const history = useQuery({ queryKey: ['messages', kbId], queryFn: () => chats.history(kbId) })

  // Same query as DocumentsPanel, which keeps it up to date.
  const docs = useQuery({ queryKey: ['documents', kbId], queryFn: () => documents.list(kbId) })
  const hasIndexed = docs.data?.some((d) => d.status === 'INDEXED')
  const isIngesting = docs.data?.some((d) => d.status === 'PENDING' || d.status === 'PROCESSING')

  useLayoutEffect(() => keepPosition(), [history.data, turn, keepPosition])

  // Grow the input with its text; its max-height makes it scroll after that.
  const fitInput = () => {
    const input = inputRef.current
    if (!input) return
    input.style.height = 'auto'
    input.style.height = `${input.scrollHeight}px`
  }
  useLayoutEffect(() => keepPosition(fitInput), [question, keepPosition])

  // The scroll area changes size with the window and with the input below it.
  useEffect(() => {
    const observer = new ResizeObserver(() => keepPosition(fitInput))
    if (scrollerRef.current) observer.observe(scrollerRef.current)
    return () => observer.disconnect()
  }, [keepPosition, scrollerRef])

  // stop a running answer when the user leaves the page or switches knowledge base
  useEffect(() => () => abortRef.current?.abort(), [kbId])

  const send = async (text: string) => {
    const q = text.trim()
    if (!q || streaming) return
    scrollToBottom()
    setStreaming(true)
    // Kept outside React state too, because the saved answer needs them once the stream has ended.
    let steps: Step[] = []
    let route: string | null = null
    const id = Symbol('turn')
    const upToDate = history.data && !history.isFetching
    const afterSequence = upToDate ? (history.data.at(-1)?.sequence_number ?? 0) : null
    setTurn({ id, afterSequence, question: q, answer: '', steps, route, error: null })
    const controller = new AbortController()
    abortRef.current = controller
    const update = (patch: (t: Turn) => Partial<Turn>) => setTurn((t) => (t?.id === id ? { ...t, ...patch(t) } : t))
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
      setTurn((t) => (t?.id === id ? null : t))
    }
  }

  const ask = () => {
    if (streaming) return
    setQuestion('')
    void send(question)
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    ask()
  }
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter that picks a word in an input method must not send. Safari reports it as keyCode 229 only.
    const composing = e.nativeEvent.isComposing || e.keyCode === 229
    if (e.key === 'Enter' && !e.shiftKey && !composing) {
      e.preventDefault()
      ask()
    }
  }

  const afterSequence = turn?.afterSequence ?? Infinity
  const messages = history.data?.filter((m) => m.sequence_number <= afterSequence)

  return (
    <section className="flex h-[80dvh] min-w-0 flex-col lg:h-auto lg:min-h-0 lg:flex-1">
      <h2 className="px-7 pt-6 pb-2 text-ink">Chat</h2>
      {/* relative: keeps absolutely positioned content (sr-only text) inside this scroll area */}
      <div ref={scrollerRef} onScroll={onScroll} className="relative min-h-0 flex-1 overflow-y-auto px-4">
        <div className="mx-auto max-w-[48rem] space-y-4 py-2">
          {history.isPending && (
            <SkeletonArea label="Loading history…" className="space-y-4">
              <Skeleton className="ml-auto h-10 w-2/5 rounded-2xl" />
              <Skeleton className="h-28 w-4/5 rounded-2xl" />
              <Skeleton className="ml-auto h-10 w-1/3 rounded-2xl" />
              <Skeleton className="h-20 w-3/5 rounded-2xl" />
            </SkeletonArea>
          )}
          <ErrorText error={history.error} />
          {history.data?.length === 0 && !turn && (
            <div className="pt-[12vh]">
              <p className="text-2xl font-light text-ink/80">Ask a question about the documents in this knowledge base.</p>
              {hasIndexed && (
                <ul className="mt-6 grid gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((text) => (
                    <li key={text}>
                      <button
                        type="button"
                        className="h-full w-full rounded-xl border border-white/15 px-4 py-3 text-left text-sm text-ink/90 hover:bg-white/10"
                        onClick={() => {
                          setQuestion(text)
                          inputRef.current?.focus()
                        }}
                      >
                        {text}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {messages?.map((m) => (
            m.role === 'USER' ? (
              <Bubble key={m.id} role="user">{m.content}</Bubble>
            ) : (
              <Fragment key={m.id}>
                {answered?.messageId === m.id && <StepTimeline steps={answered.steps} route={answered.route} answering />}
                <Bubble role="ai"><Answer content={m.content} /></Bubble>
                <Sources sources={m.sources} />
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
              {turn.error && !streaming && (
                <button
                  type="button"
                  className="rounded-full border border-white/20 px-4 py-1.5 text-sm text-ink hover:bg-white/10"
                  onClick={() => void send(turn.question)}
                >
                  Retry
                </button>
              )}
            </>
          )}
        </div>
      </div>
      {/* Extra bottom space between lg and xl keeps the bar clear of the Test mode button. */}
      <div className="relative px-4 py-3 lg:max-xl:pb-16">
        {!following && (
          <button
            type="button"
            className="absolute bottom-full left-1/2 mb-2 flex -translate-x-1/2 animate-in items-center fade-in-0 gap-1.5 rounded-full border border-white/20 bg-raised px-3 py-1.5 text-xs text-ink shadow-lg hover:bg-line"
            onClick={scrollToBottom}
          >
            <ArrowDownIcon className="size-3.5" />
            Jump to latest
          </button>
        )}
        {docs.data && !hasIndexed && (
          <p role="status" className="mx-auto mb-2 max-w-[40rem] px-6 text-xs text-amber-300">
            {isIngesting
              ? 'Your documents are still being processed. Answers cannot use them yet.'
              : 'No document is ready to search. Upload a PDF or Markdown file first.'}
          </p>
        )}
        <form
          onSubmit={submit}
          className="mx-auto flex max-w-[40rem] items-end gap-3 rounded-[2rem] bg-panel py-2.5 pr-3 pl-6 focus-within:ring-1 focus-within:ring-white/30"
        >
          <textarea
            aria-label="Question"
            ref={inputRef}
            rows={1}
            placeholder="Ask a question…"
            title="Enter to send, Shift+Enter for a new line"
            className="max-h-40 min-w-0 flex-1 resize-none overflow-y-auto bg-transparent py-2 text-sm text-ink outline-none placeholder:text-muted"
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
