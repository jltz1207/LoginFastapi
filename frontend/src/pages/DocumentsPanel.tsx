import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, type RefObject } from 'react'
import { ALLOWED_EXTENSIONS, documents } from '../api/endpoints'
import type { DocumentInfo, IngestionStatus } from '../api/types'
import DeleteButton from '../components/DeleteButton'
import { PlusIcon } from '../components/icons'
import { Skeleton, SkeletonArea } from '../components/shadcn/skeleton'
import { ErrorText } from '../components/ui'
import { useFileDrop } from './useFileDrop'
import { useUploadQueue, type UploadItem } from './useUploadQueue'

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
function DocumentRow({
  doc,
  kbId,
  focusAfterDelete,
}: {
  doc: DocumentInfo
  kbId: string
  focusAfterDelete: RefObject<HTMLElement | null>
}) {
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

  return (
    <li className="animate-in py-3 fade-in-0">
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-sm font-medium" title={current.filename}>{current.filename}</span>
        <span className={`rounded px-2 py-0.5 text-xs font-medium ${badge[current.status]}`}>{current.status}</span>
        <DeleteButton
          name={current.filename}
          description="This permanently deletes the document. Later answers will not use it."
          onDelete={() => documents.remove(doc.id)}
          onDeleted={() => void queryClient.invalidateQueries({ queryKey: ['documents', kbId] })}
          focusAfterDelete={focusAfterDelete}
          disabled={current.status === 'PROCESSING'}
          title={current.status === 'PROCESSING' ? 'Cannot delete while it is being processed' : undefined}
        />
      </div>
      <p className="mt-1 text-xs text-muted">
        {formatSize(current.file_size_bytes)}
        {current.chunk_count != null && ` · ${current.chunk_count} chunks`}
        {current.indexed_at && ` · indexed ${new Date(current.indexed_at).toLocaleString()}`}
      </p>
      {current.error_message && <p className="mt-1 text-xs text-red-300">{current.error_message}</p>}
    </li>
  )
}

function UploadStatus({ items, onDismiss }: { items: UploadItem[]; onDismiss: () => void }) {
  const active = items.filter((i) => i.state !== 'failed')
  const failed = items.filter((i) => i.state === 'failed')
  return (
    <>
      {active.length > 0 && (
        <ul className="mb-3 max-h-40 shrink-0 space-y-1 overflow-y-auto px-3 text-xs text-muted">
          {active.map((i) => (
            <li key={i.id} className="flex justify-between gap-2">
              <span className="min-w-0 truncate" title={i.file.name}>{i.file.name}</span>
              <span className="shrink-0">{i.state === 'uploading' ? 'Uploading…' : 'Waiting…'}</span>
            </li>
          ))}
        </ul>
      )}
      {failed.length > 0 && (
        <div role="alert" className="mb-3 rounded-md border border-red-400/30 bg-red-950/60 px-3 py-2 text-xs text-red-200">
          <ul className="max-h-40 space-y-1 overflow-y-auto">
            {failed.map((i) => (
              <li key={i.id} className="break-words"><strong>{i.file.name}</strong>: {i.error}</li>
            ))}
          </ul>
          <button type="button" className="mt-2 underline hover:text-white" onClick={onDismiss}>Dismiss</button>
        </div>
      )}
    </>
  )
}

export default function DocumentsPanel({ kbId }: { kbId: string }) {
  const list = useQuery({ queryKey: ['documents', kbId], queryFn: () => documents.list(kbId) })
  const { items, add, dismissFailed } = useUploadQueue(kbId)
  const { zoneRef, drag } = useFileDrop<HTMLElement>(add)
  const heading = useRef<HTMLHeadingElement>(null)
  const left = items.filter((i) => i.state !== 'failed').length

  return (
    <section
      ref={zoneRef}
      className="relative flex shrink-0 flex-col bg-panel p-4 lg:w-1/4 lg:min-w-80 lg:rounded-tr-3xl lg:px-2.5"
    >
      {drag !== 'none' && (
        // pointer-events-none keeps the drag events on the elements below
        <div
          className={`pointer-events-none absolute inset-2 z-10 flex animate-in fade-in-0 items-center justify-center rounded-2xl border-2 border-dashed text-center text-sm font-medium ${
            drag === 'zone' ? 'border-accent bg-canvas/95 text-ink' : 'border-white/40 bg-canvas/80 text-muted'
          }`}
        >
          Drop PDF or Markdown files here
        </div>
      )}
      <h2 ref={heading} tabIndex={-1} className="px-3 py-2 text-ink outline-none">Documents</h2>
      <label className="mt-3 flex cursor-pointer items-center justify-center gap-2 rounded-full bg-control px-4 py-2 text-sm font-medium focus-within:ring-2 focus-within:ring-white/60 hover:bg-white/15">
        <PlusIcon className="size-4" />
        Upload
        <input
          type="file"
          multiple
          className="sr-only"
          accept={ALLOWED_EXTENSIONS.map((e) => `.${e}`).join(',')}
          onChange={(e) => {
            add(e.target.files ?? [])
            // so that choosing the same file again is a change too
            e.target.value = ''
          }}
        />
      </label>
      <p className="mt-2 mb-3 text-center text-xs text-muted">Drop files here or upload. PDF or Markdown, up to 10 MB each.</p>
      <span role="status" className="sr-only">
        {left > 0 ? `Uploading, ${left} ${left === 1 ? 'file' : 'files'} left` : ''}
      </span>
      <UploadStatus items={items} onDismiss={dismissFailed} />
      <ErrorText error={list.error} />
      <div className="min-h-0 flex-1 overflow-y-auto px-3">
        {list.isPending && (
          <SkeletonArea label="Loading documents…" className="space-y-6 py-3">
            {[0, 1, 2].map((i) => (
              <div key={i} className="space-y-2">
                <Skeleton className="h-5" />
                <Skeleton className="h-3 w-2/3" />
              </div>
            ))}
          </SkeletonArea>
        )}
        {list.data?.length === 0 && <p className="py-8 text-center text-sm text-muted">No documents yet.</p>}
        <ul className="divide-y divide-white/10">
          {list.data?.map((doc) => <DocumentRow key={doc.id} doc={doc} kbId={kbId} focusAfterDelete={heading} />)}
        </ul>
      </div>
    </section>
  )
}
