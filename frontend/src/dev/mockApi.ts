import type { ChatEvent, ChatMessage, ChatSource, DocumentInfo, KnowledgeBase, User } from '../api/types'

// In-memory stand-in for the backend, used in test mode only. A page reload resets the data.
// - A question containing "error" makes the chat answer fail.
// - A question containing "markdown" is answered with tables, code blocks and lists.
// - A question containing "web" goes through the web search steps, which repeat "grade_docs".
// - "web", "summar" and "which documents" change the sources of the answer (see mockSources).
// - An uploaded file whose name contains "fail" ends as FAILED; with "reject" the upload itself fails.
// - Deleting a document or knowledge base whose name contains "locked" fails.

const DELAY_MS = 300
const PENDING_MS = 2000
const PROCESSING_MS = 6000

const now = () => new Date().toISOString()
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

let user: User = {
  id: 'test-user',
  tenant_id: 'test-tenant',
  email: 'test@example.com',
  username: 'test-user',
  is_active: true,
}

const newKb = (id: string, title: string): KnowledgeBase => ({
  id,
  tenant_id: user.tenant_id,
  user_id: user.id,
  title,
  status: 'ACTIVE',
  last_message_at: null,
  created_dt: now(),
  modified_dt: null,
  deleted_at: null,
})

const newDocument = (kbId: string, filename: string, size: number): DocumentInfo => {
  const extension = filename.split('.').pop()?.toLowerCase() ?? ''
  return {
    id: crypto.randomUUID(),
    knowledge_base_id: kbId,
    tenant_id: user.tenant_id,
    user_id: user.id,
    filename,
    file_extension: extension,
    file_size_bytes: size,
    mime_type: extension === 'pdf' ? 'application/pdf' : 'text/markdown',
    status: 'PENDING',
    page_count: null,
    chunk_count: null,
    error_message: null,
    indexed_at: null,
    has_summary: false,
    created_dt: now(),
    created_by: user.id,
    modified_dt: null,
    modified_by: null,
  }
}

const newMessage = (
  kbId: string,
  role: ChatMessage['role'],
  content: string,
  sources: ChatMessage['sources'] = null,
): ChatMessage => ({
  id: crypto.randomUUID(),
  knowledge_base_id: kbId,
  sequence_number: messages.length + 1,
  role,
  content,
  status: 'SENT',
  model: role === 'AI' ? 'test-mode' : null,
  sources,
  created_dt: now(),
})

let kbs: KnowledgeBase[] = [newKb('demo', 'Demo knowledge base'), newKb('empty', 'Empty knowledge base')]
let docs: DocumentInfo[] = [
  { ...newDocument('demo', 'handbook.pdf', 482_133), status: 'INDEXED', chunk_count: 42, indexed_at: now(), has_summary: true },
  { ...newDocument('demo', 'broken.md', 2_048), status: 'FAILED', error_message: 'Test mode: example of a failed document' },
]
let messages: ChatMessage[] = []
messages.push(newMessage('demo', 'USER', 'What is this knowledge base?'))
messages.push(newMessage('demo', 'AI', 'A **demo** with fake data. Nothing here reaches a backend.',
  // the format of messages saved before 2026-12-29
  'Document 1: An old message keeps its sources as one string.\nDocument 2: It is shown as plain text.'))

/** Moves an uploaded document through PENDING → PROCESSING → INDEXED / FAILED by its age. */
function advance(doc: DocumentInfo): DocumentInfo {
  if (doc.status === 'INDEXED' || doc.status === 'FAILED') return doc
  const age = Date.now() - Date.parse(doc.created_dt!)
  if (age < PENDING_MS) return doc
  if (age < PROCESSING_MS) doc.status = 'PROCESSING'
  else if (doc.filename.toLowerCase().includes('fail')) {
    doc.status = 'FAILED'
    doc.error_message = 'Test mode: simulated ingestion failure'
  } else {
    Object.assign(doc, { status: 'INDEXED', chunk_count: 12, indexed_at: now(), has_summary: true })
  }
  return doc
}

const json = (body: unknown, status = 200) => Response.json(body, { status })
const locked = (name?: string) =>
  name?.toLowerCase().includes('locked') ? json({ detail: 'Test mode: simulated delete error' }, 409) : null
const notFound = () => json({ detail: 'Not found' }, 404)

const MARKDOWN_ANSWER = `### Tables

| Setting | Default | Description | Where it is read | Changed by |
|---|:---:|---|---|---:|
| \`PARTITION_METHOD\` | 3 | One collection per tenant | \`app/vectorstore/collection_manager.py\` | restart |
| \`GRAPH_STRATEGY\` | 4 | Routed graph | \`app/agent/graphs/base.py\` | restart |

### Code

\`\`\`python
# A line that is too long for a phone, so it has to scroll inside the block and not widen the page
def greet(name: str = "world") -> str:
    return f"Hello, {name}! <b>not bold</b>"
\`\`\`

\`\`\`sql
SELECT id, filename FROM documents WHERE status = 'INDEXED' ORDER BY indexed_at DESC LIMIT 10;
\`\`\`

\`\`\`brainfuck
+++ a language without highlighting +++
\`\`\`

    an indented block without a language

### Lists

- [x] Finished task
- [ ] Open task

1. First
   - Nested
2. Second, with a [link](https://example.com) and a footnote[^1]

<img src="x" onerror="alert('raw HTML must not run')">

[^1]: The footnote text.`

/** One example of each kind of source the backend returns. */
function mockSources(kbId: string, question: string): ChatSource[] {
  const q = question.toLowerCase()
  const kbDocs = docs.filter((d) => d.knowledge_base_id === kbId && d.status === 'INDEXED')
  let sources: Partial<ChatSource>[]
  if (q.includes('web')) {
    sources = [
      { url: 'https://www.example.com/articles/1', content: 'Example article\nText of the first web result.' },
      { url: 'https://example.org/a-very-long-path/that-has-to-wrap-on-a-phone/index.html?query=value', content: 'Another page\nText of the second web result.' },
      { url: 'javascript:alert(1)', content: 'A result with an address that must not become a link.' },
    ]
  } else if (q.includes('which documents')) {
    sources = kbDocs.map((d) => ({ document_id: d.id, filename: d.filename }))
  } else if (q.includes('summar')) {
    sources = Array.from({ length: 9 }, (_, i) => ({
      document_id: `summary-${i + 1}`,
      filename: `report-with-a-rather-long-file-name-${i + 1}.pdf`,
      content: `Summary of report ${i + 1}.`,
    }))
  } else {
    sources = kbDocs.flatMap((d) => [
      { document_id: d.id, filename: d.filename, content: 'First chunk.\nDocument 2: this line is part of the first chunk. <b>Not bold</b>' },
      { document_id: d.id, filename: d.filename, content: 'Second chunk of the same file. '.repeat(40) },
    ])
    sources.push({ document_id: 'deleted', content: 'A chunk whose file name is not known.' })
  }
  return sources.map((s, i) => ({ number: i + 1, document_id: null, filename: null, content: null, url: null, ...s }))
}

function chat(kbId: string, question: string, signal?: AbortSignal | null): Response {
  const encoder = new TextEncoder()
  const answer = question.toLowerCase().includes('markdown') ? MARKDOWN_ANSWER : `This is a **test mode** answer to:\n\n> ${question.replace(/\n/g, '\n> ')}\n\n- No backend was called\n- The text is streamed in small pieces, like a real answer`

  async function* events(): AsyncGenerator<ChatEvent> {
    yield { type: 'status', node: 'resolve' }
    await sleep(400)
    yield { type: 'status', node: 'route' }
    await sleep(400)
    yield { type: 'route', route: 'LOOKUP' }
    yield { type: 'status', node: 'retrieve_docs' }
    await sleep(600)
    if (question.toLowerCase().includes('error')) {
      // Like the backend: the question of a failed turn is saved, without an answer.
      messages.push(newMessage(kbId, 'USER', question))
      yield { type: 'error', message: 'Test mode: simulated chat error' }
      yield { type: 'done' }
      return
    }
    if (question.toLowerCase().includes('web')) {
      for (const node of ['grade_docs', 'rewrite_question', 'web_searcher', 'grade_docs']) {
        yield { type: 'status', node }
        await sleep(1500)
      }
    }
    yield { type: 'status', node: 'generate' }
    for (const content of answer.match(/\s*\S+/g) ?? []) {
      await sleep(50)
      yield { type: 'token', content }
    }
    messages.push(newMessage(kbId, 'USER', question), newMessage(kbId, 'AI', answer, mockSources(kbId, question)))
    kbs = kbs.map((k) => (k.id === kbId ? { ...k, last_message_at: now() } : k))
    yield { type: 'done' }
  }

  const source = events()
  const body = new ReadableStream<Uint8Array>({
    async pull(controller) {
      const { value, done } = await source.next()
      if (signal?.aborted) controller.error(signal.reason)
      else if (done) controller.close()
      else controller.enqueue(encoder.encode(`data: ${JSON.stringify(value)}\n\n`))
    },
  })
  return new Response(body, { headers: { 'Content-Type': 'text/event-stream' } })
}

/** Same contract as fetch, for a path below API_BASE. */
export async function mockFetch(path: string, init: RequestInit = {}): Promise<Response> {
  await sleep(DELAY_MS)
  init.signal?.throwIfAborted()
  const url = new URL(path, window.location.origin)
  const body = typeof init.body === 'string' ? JSON.parse(init.body) : {}
  const route = `${init.method ?? 'GET'} ${url.pathname}`
  let id: string | undefined

  if (route === 'POST /users/login' || route === 'POST /users/register') {
    // Any credentials work.
    user = { ...user, email: body.email ?? user.email, username: body.username ?? user.username }
    return json({ ...user, token: 'test-mode-token' })
  }
  if (/^POST \/users\/(update|email|password)$/.test(route)) {
    user = { ...user, email: body.email ?? user.email, username: body.username ?? user.username }
    return json(user)
  }

  if (route === 'GET /knowledgeBases') return json(kbs)
  if (route === 'POST /knowledgeBases/create') {
    const kb = newKb(crypto.randomUUID(), body.title)
    kbs = [kb, ...kbs]
    return json(kb)
  }
  if (route === 'POST /knowledgeBases/upload') {
    const form = init.body as FormData
    const file = form.get('file') as File
    if (file.name.toLowerCase().includes('reject')) return json({ detail: 'Test mode: simulated upload error' }, 500)
    const doc = newDocument(String(form.get('knowledge_base_id')), file.name, file.size)
    docs = [doc, ...docs]
    return json({ success: true, message: 'Queued', document: doc }, 202)
  }

  id = route.match(/^GET \/knowledgeBases\/documents\/([^/]+)$/)?.[1]
  if (id) {
    const doc = docs.find((d) => d.id === id)
    return doc ? json(advance(doc)) : notFound()
  }
  id = route.match(/^DELETE \/knowledgeBases\/documents\/([^/]+)$/)?.[1]
  if (id) {
    const error = locked(docs.find((d) => d.id === id)?.filename)
    if (error) return error
    docs = docs.filter((d) => d.id !== id)
    return new Response(null, { status: 204 })
  }
  id = route.match(/^GET \/knowledgeBases\/([^/]+)\/documents$/)?.[1]
  if (id) return json(docs.filter((d) => d.knowledge_base_id === id).map(advance))
  id = route.match(/^DELETE \/knowledgeBases\/([^/]+)$/)?.[1]
  if (id) {
    const error = locked(kbs.find((k) => k.id === id)?.title)
    if (error) return error
    kbs = kbs.filter((k) => k.id !== id)
    docs = docs.filter((d) => d.knowledge_base_id !== id)
    messages = messages.filter((m) => m.knowledge_base_id !== id)
    return new Response(null, { status: 204 })
  }

  if (route === 'GET /chats/messages') {
    const kbId = url.searchParams.get('knowledge_base_id')
    return json(messages.filter((m) => m.knowledge_base_id === kbId))
  }
  if (route === 'POST /chats/chat') return chat(body.knowledge_base_id, body.question, init.signal)

  return json({ detail: `Test mode: no mock for ${route}` }, 501)
}
