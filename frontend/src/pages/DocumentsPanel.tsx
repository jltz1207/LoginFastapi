import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, documents } from '../api/endpoints'
import type { DocumentInfo, IngestionStatus } from '../api/types'
import { Button, Card, ErrorText } from '../components/ui'

const POLL_MS = 2000
const isTerminal = (s: IngestionStatus) => s === 'INDEXED' || s === 'FAILED'

const badge: Record<IngestionStatus, string> = {
  PENDING: 'bg-slate-100 text-slate-700',
  PROCESSING: 'bg-amber-100 text-amber-800',
  INDEXED: 'bg-green-100 text-green-800',
  FAILED: 'bg-red-100 text-red-800',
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
    <li className="py-2">
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-sm font-medium" title={current.filename}>{current.filename}</span>
        <span className={`rounded px-2 py-0.5 text-xs font-medium ${badge[current.status]}`}>{current.status}</span>
        <Button
          variant="danger"
          className="!px-2 !py-0.5 text-xs"
          disabled={remove.isPending || current.status === 'PROCESSING'}
          title={current.status === 'PROCESSING' ? 'Cannot delete while it is being processed' : undefined}
          onClick={() => confirm(`Delete "${current.filename}"?`) && remove.mutate()}
        >
          Delete
        </Button>
      </div>
      <p className="mt-0.5 text-xs text-slate-500">
        {formatSize(current.file_size_bytes)}
        {current.chunk_count != null && ` · ${current.chunk_count} chunks`}
        {current.indexed_at && ` · indexed ${new Date(current.indexed_at).toLocaleString()}`}
      </p>
      {current.error_message && <p className="mt-1 text-xs text-red-700">{current.error_message}</p>}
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
    <Card
      title="Documents"
      actions={
        <label className="cursor-pointer rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700">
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
      }
    >
      <p className="mb-2 text-xs text-slate-500">PDF or Markdown, up to 10 MB.</p>
      <ErrorText error={fileError ?? upload.error ?? list.error} />
      {list.isPending && <p className="text-sm text-slate-500">Loading…</p>}
      {list.data?.length === 0 && <p className="text-sm text-slate-500">No documents yet.</p>}
      <ul className="divide-y divide-slate-100">
        {list.data?.map((doc) => <DocumentRow key={doc.id} doc={doc} kbId={kbId} />)}
      </ul>
    </Card>
  )
}
