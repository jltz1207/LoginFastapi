// The steps of one chat turn, built from its `status` events.

// Node names come from STATUS_NODES in app/api/v1/endpoints/chats.py.
const STEP_LABELS: Record<string, string> = {
  resolve: 'Understanding the question',
  route: 'Choosing how to answer',
  retrieve_docs: 'Searching documents',
  grade_docs: 'Checking relevance',
  rewrite_question: 'Rewriting the question',
  web_searcher: 'Searching the web',
  generate: 'Writing the answer',
  finalize: 'Finishing the answer',
  global: 'Reading document summaries',
  metadata: 'Looking up document details',
  multi_hop: 'Answering step by step',
  no_retrieval: 'Answering from general knowledge',
  meta: 'Answering about this assistant',
}

// Route values come from app/routing/taxonomy.py.
const ROUTE_LABELS: Record<string, string> = {
  LOOKUP: 'Document search',
  GLOBAL: 'Summary of all documents',
  METADATA: 'Document details',
  MULTI_HOP: 'Multi-step search',
  NO_RETRIEVAL: 'General knowledge',
  META: 'About this assistant',
}

export const stepLabel = (node: string) => STEP_LABELS[node] ?? 'Working'
export const routeLabel = (route: string | null) => (route && ROUTE_LABELS[route]) || null

export type StepState = 'running' | 'done' | 'stopped'

export interface Step {
  node: string
  state: StepState
  /** performance.now() values. The API only reports when a step starts, so times are measured here. */
  startedAt: number
  endedAt: number | null
}

/** Ends the running step, if there is one. A finished turn must leave no step running. */
export function endSteps(steps: Step[], state: Exclude<StepState, 'running'>): Step[] {
  const endedAt = performance.now()
  return steps.map((s) => (s.state === 'running' ? { ...s, state, endedAt } : s))
}

/** Nodes run one after another, so a new step ends the one before it. A node can run more than once. */
export function startStep(steps: Step[], node: string): Step[] {
  return [...endSteps(steps, 'done'), { node, state: 'running', startedAt: performance.now(), endedAt: null }]
}

export function formatDuration(ms: number): string {
  const seconds = Math.floor(ms / 1000)
  if (seconds < 1) return '<1s'
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`
}
