import { apiFetch, apiJson, jsonBody } from './client'
import type {
  ChatMessage,
  DocumentInfo,
  DocumentUploadResponse,
  KnowledgeBase,
  LoginRequest,
  RegisterRequest,
  User,
} from './types'

// Mirrors the checks in app/api/v1/endpoints/knowledgeBases.py (base_loader.SUPPORTED_EXTENSIONS).
export const ALLOWED_EXTENSIONS = ['pdf', 'md'] as const
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024

export const users = {
  login: (body: LoginRequest) => apiJson<User>('/users/login', jsonBody(body)),
  register: (body: RegisterRequest) => apiJson<User>('/users/register', jsonBody(body)),
  update: (body: { id: string; username?: string; first_name?: string | null; last_name?: string | null }) =>
    apiJson<User>('/users/update', jsonBody(body)),
  changeEmail: (body: { id: string; email: string; current_password: string }) =>
    apiJson<User>('/users/email', jsonBody(body)),
  changePassword: (body: { id: string; password: string; current_password: string }) =>
    apiJson<User>('/users/password', jsonBody(body)),
}

export const knowledgeBases = {
  list: () => apiJson<KnowledgeBase[]>('/knowledgeBases'),
  create: (title: string) => apiJson<KnowledgeBase>('/knowledgeBases/create', jsonBody({ title })),
  remove: (id: string) => apiFetch(`/knowledgeBases/${id}`, { method: 'DELETE' }).then(() => undefined),
}

export const documents = {
  list: (kbId: string) => apiJson<DocumentInfo[]>(`/knowledgeBases/${kbId}/documents`),
  get: (id: string) => apiJson<DocumentInfo>(`/knowledgeBases/documents/${id}`),
  upload: (kbId: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    form.append('knowledge_base_id', kbId)
    return apiJson<DocumentUploadResponse>('/knowledgeBases/upload', { method: 'POST', body: form })
  },
  remove: (id: string) =>
    apiFetch(`/knowledgeBases/documents/${id}`, { method: 'DELETE' }).then(() => undefined),
}

export const chats = {
  history: (kbId: string) =>
    apiJson<ChatMessage[]>(`/chats/messages?knowledge_base_id=${encodeURIComponent(kbId)}`),
}
