// Hand-written mirrors of app/schemas/*.py. Keep in sync when the backend changes.

export interface User {
  id: string
  tenant_id: string
  email: string
  username: string
  is_active: boolean
  token?: string | null
}

export interface RegisterRequest {
  email: string
  username: string
  password: string
  tenant_slug: string
  first_name?: string | null
  last_name?: string | null
}

export interface LoginRequest {
  email?: string
  username?: string
  tenant_slug?: string
  password: string
}

export interface KnowledgeBase {
  id: string
  tenant_id: string
  user_id: string
  title: string
  status: string
  last_message_at: string | null
  created_dt: string | null
  modified_dt: string | null
  deleted_at: string | null
}

export type IngestionStatus = 'PENDING' | 'PROCESSING' | 'INDEXED' | 'FAILED'

export interface DocumentInfo {
  id: string
  knowledge_base_id: string
  tenant_id: string
  user_id: string
  filename: string
  file_extension: string
  file_size_bytes: number
  mime_type: string
  status: IngestionStatus
  page_count: number | null
  chunk_count: number | null
  error_message: string | null
  indexed_at: string | null
  has_summary: boolean
  created_dt: string | null
  created_by: string | null
  modified_dt: string | null
  modified_by: string | null
}

export interface DocumentUploadResponse {
  success: boolean
  message: string
  document: DocumentInfo
}

export type Role = 'USER' | 'AI' | 'SYSTEM'

/** Something the LLM was given to answer with. Fields a source does not have are null. */
export interface ChatSource {
  number: number
  document_id: string | null
  filename: string | null
  /** Chunk, summary or web page text. null when the answer only lists documents. */
  content: string | null
  /** Web search results only */
  url: string | null
}

export interface ChatMessage {
  id: string
  knowledge_base_id: string
  sequence_number: number
  role: Role
  content: string
  status: 'SENT' | 'STREAMING' | 'FAILED'
  model: string | null
  /** One formatted string on messages from before 2026-12-29 */
  sources: ChatSource[] | string | null
  created_dt: string | null
}

/** One `data: {json}` event of POST /chats/chat. */
export type ChatEvent =
  | { type: 'status'; node: string }
  | { type: 'route'; route: string }
  | { type: 'token'; content: string }
  | { type: 'error'; message: string }
  | { type: 'done' }
