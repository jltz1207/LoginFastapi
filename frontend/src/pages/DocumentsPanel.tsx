import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, documents } from '../api/endpoints'
import type { DocumentInfo, IngestionStatus } from '../api/types'
import { PlusIcon } from '../components/icons'
import { Button, ErrorText } from '../components/ui'

const POLL_MS = 2000
const isTerminal = (s: IngestionStatus) => s === 'INDEXED' || s === 'FAILED'

const badge: Record<IngestionStatus, string> = {
  PENDING: 'bg-white/10 text-neutral-300',
  PROCESSING: 'bg-amber-400/15 text-amber-300',
  INDEXED: 'bg-emerald-400/15 text-emerald-300',
  FAILED: 'bg-red-400/15 text-red-300',
}

function formatSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(1)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/** Polls GET /knowledgeBases/documents/{id} until the document is INDEXED or FAILED. */
function DocumentRow({ doc, kbId }: { doc: DocumentInfo; kbId: string }) {
  const queryClient = useQueryClient()
  const status = useQuery({
    queryKey: ['document', doc.id],
    queryFn: () => documents.get(doc.id),
    initialData: doc,
    enabled: !isTerminal(doc.status),
    refetchInterval: (q) => (q.state.data && isTerminal(q.state.data.status) ? false : POLL_MS),
  })
  // A list refetch can deliver the final state first. That disables polling, so status.data stays stale.
  const current = isTerminal(doc.status) ? doc : (status.data ?? doc)
  const done = isTerminal(current.status)

  useEffect(() => {
    // refresh the list once polling has reached a final state, so it shows the same data
    if (done && !isTerminal(doc.status)) {
      void queryClient.invalidateQueries({ queryKey: ['documents', kbId] })
    }
  }, [done, doc.status, kbId, queryClient])

  const remove = useMutation({
    mutationFn: () => documents.remove(doc.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['documents', kbId] }),
  })

  return (
    <li className="py-3">
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-sm font-medium" title={current.filename}>{current.filename}</span>
        <span className={`rounded px-2 py-0.5 text-xs font-medium ${badge[current.status]}`}>{current.status}</span>
        <Button
          variant="danger"
          className="!px-2 !py-0.5 !text-xs"
          disabled={remove.isPending || current.status === 'PROCESSING'}
          title={current.status === 'PROCESSING' ? 'Cannot delete while it is being processed' : undefined}
          onClick={() => confirm(`Delete "${current.filename}"?`) && remove.mutate()}
        >
          Delete
        </Button>
      </div>
      <p className="mt-1 text-xs text-muted">
        {formatSize(current.file_size_bytes)}
        {current.chunk_count != null && ` · ${current.chunk_count} chunks`}
        {current.indexed_at && ` · indexed ${new Date(current.indexed_at).toLocaleString()}`}
      </p>
      {current.error_message && <p className="mt-1 text-xs text-red-300">{current.error_message}</p>}
      <ErrorText error={remove.error} />
    </li>
  )
}

export default function DocumentsPanel({ kbId }: { kbId: string }) {
  const queryClient = useQueryClient()
  const fileInput = useRef<HTMLInputElement>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const list = useQuery({ queryKey: ['documents', kbId], queryFn: () => documents.list(kbId) })

  const upload = useMutation({
    mutationFn: (file: File) => documents.upload(kbId, file),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['documents', kbId] }),
    onSettled: () => {
      if (fileInput.current) fileInput.current.value = ''
    },
  })

  const onFile = (file: File | undefined) => {
    setFileError(null)
    upload.reset()
    if (!file) return
    const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
    if (!(ALLOWED_EXTENSIONS as readonly string[]).includes(ext)) {
      setFileError(`Only ${ALLOWED_EXTENSIONS.map((e) => `.${e}`).join(', ')} files are allowed.`)
    } else if (file.size > MAX_UPLOAD_BYTES) {
      setFileError('File size is too large. Limit: 10 MB.')
    } else {
      upload.mutate(file)
      return
    }
    if (fileInput.current) fileInput.current.value = ''
  }

  return (
    <section className="flex shrink-0 flex-col bg-panel p-4 lg:w-1/4 lg:min-w-80 lg:rounded-tr-3xl lg:px-2.5">
      <h2 className="px-3 py-2 text-ink">Documents</h2>
      <label className="mt-3 flex cursor-pointer items-center justify-center gap-2 rounded-full bg-control px-4 py-2 text-sm font-medium focus-within:ring-2 focus-within:ring-white/60 hover:bg-white/15">
        <PlusIcon className="size-4" />
        {upload.isPending ? 'Uploading…' : 'Upload'}
        <input
          ref={fileInput}
          type="file"
          className="sr-only"
          accept={ALLOWED_EXTENSIONS.map((e) => `.${e}`).join(',')}
          disabled={upload.isPending}
          onChange={(e) => onFile(e.target.files?.[0])}
        />
      </label>
      <p className="mt-2 mb-3 text-center text-xs text-muted">PDF or Markdown, up to 10 MB.</p>
      <ErrorText error={fileError ?? upload.error ?? list.error} />
      <div className="min-h-0 flex-1 overflow-y-auto px-3">
        {list.isPending && <p className="text-sm text-muted">Loading…</p>}
        {list.data?.length === 0 && <p className="py-8 text-center text-sm text-muted">No documents yet.</p>}
        <ul className="divide-y divide-white/10">
          {list.data?.map((doc) => <DocumentRow key={doc.id} doc={doc} kbId={kbId} />)}
        </ul>
      </div>
    </section>
  )
}
