import { useEffect, useState } from 'react'
import { formatDuration, routeLabel, stepLabel, type Step, type StepState } from '../pages/chatSteps'
import { CheckIcon, ChevronIcon, StopIcon } from './icons'

function StateIcon({ state }: { state: StepState }) {
  if (state === 'done') return <CheckIcon className="size-4 text-emerald-300" />
  if (state === 'stopped') return <StopIcon className="size-4 text-muted" />
  return (
    <span className="flex size-4 shrink-0 items-center justify-center">
      <span className="size-3 rounded-full border-2 border-white/25 border-t-white motion-safe:animate-spin" />
    </span>
  )
}

/** Progress of one answer. Open until the answer starts, then one line that can be opened again. */
export default function StepTimeline({
  steps,
  route,
  answering,
}: {
  steps: Step[]
  route: string | null
  answering: boolean
}) {
  const [userOpen, setUserOpen] = useState<boolean | null>(null)
  const [now, setNow] = useState(() => performance.now())
  const last = steps.at(-1)
  const running = last?.state === 'running'

  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => setNow(performance.now()), 1000)
    return () => clearInterval(timer)
  }, [running])

  if (!last) return null

  const open = userOpen ?? !answering
  // `now` can be up to a second older than a step that has just started
  const elapsed = (from: Step, to: Step) => formatDuration(Math.max(0, (to.endedAt ?? now) - from.startedAt))
  const total = elapsed(steps[0], last)
  const count = `${steps.length} ${steps.length === 1 ? 'step' : 'steps'}`
  const summary = running
    ? `${stepLabel(last.node)}…`
    : [last.state === 'stopped' ? 'Stopped' : 'Answered', count, routeLabel(route)].filter(Boolean).join(' · ')

  return (
    <div className="text-sm text-muted">
      <button
        type="button"
        aria-expanded={open}
        className="flex max-w-full items-center gap-2 rounded-md px-1 py-0.5 text-left hover:text-ink"
        onClick={() => setUserOpen(!open)}
      >
        <StateIcon state={last.state} />
        <span className="min-w-0 truncate">{summary}</span>
        <span className="shrink-0 tabular-nums">{total}</span>
        <ChevronIcon className={`size-4 motion-safe:transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <ol className="mt-1 ml-3 animate-in space-y-1 fade-in-0 border-l border-white/15 py-1 pl-4">
          {/* Steps are only ever appended and a node can repeat, so the index is the stable key. */}
          {steps.map((step, i) => (
            <li key={i} className={`flex items-center gap-2 ${step.state === 'running' ? 'text-ink' : ''}`}>
              <StateIcon state={step.state} />
              <span className="min-w-0">{stepLabel(step.node)}</span>
              <span className="shrink-0 text-xs tabular-nums">{elapsed(step, step)}</span>
              {step.state === 'stopped' && <span className="text-xs">stopped</span>}
            </li>
          ))}
        </ol>
      )}
      {/* Announces each new step, without the seconds that change all the time. */}
      <span role="status" className="sr-only">{running ? stepLabel(last.node) : ''}</span>
    </div>
  )
}
