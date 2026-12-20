import { apiFetch } from './client'
import type { ChatEvent } from './types'

/**
 * POST /chats/chat answers with Server-Sent Events. EventSource only does GET, so the
 * body is read with fetch + ReadableStream and split into `data: {json}` events here.
 */
export async function streamChat(
  body: { knowledge_base_id: string; question: string },
  onEvent: (event: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await apiFetch('/chats/chat', {
    method: 'POST',
    body: JSON.stringify(body),
    headers: { Accept: 'text/event-stream' },
    signal,
  })
  if (!res.body) throw new Error('The response has no body to stream.')

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    // Events end with a blank line; keep the unfinished tail for the next chunk.
    const events = buffer.split(/\r?\n\r?\n/)
    buffer = events.pop() ?? ''
    for (const raw of events) dispatch(raw, onEvent)
  }
  if (buffer.trim()) dispatch(buffer, onEvent)
}

function dispatch(raw: string, onEvent: (event: ChatEvent) => void): void {
  // Lines starting with ':' are comments (e.g. keep-alives); several data lines join with \n.
  const data = raw
    .split(/\r?\n/)
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).replace(/^ /, ''))
    .join('\n')
  if (!data) return
  try {
    onEvent(JSON.parse(data) as ChatEvent)
  } catch {
    // ignore a malformed event rather than abort the whole answer
  }
}
