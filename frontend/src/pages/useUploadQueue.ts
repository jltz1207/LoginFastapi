import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useRef, useState } from 'react'
import { ApiError } from '../api/client'
import { ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, documents } from '../api/endpoints'

export interface UploadItem {
  id: number
  file: File
  state: 'waiting' | 'uploading' | 'failed'
  error: string | null
}

let nextId = 1

/** Same checks as the backend, so a bad file is refused without sending it. */
function rejectReason(file: File): string | null {
  const extension = file.name.includes('.') ? file.name.split('.').pop()!.toLowerCase() : ''
  if (!(ALLOWED_EXTENSIONS as readonly string[]).includes(extension)) {
    return `Only ${ALLOWED_EXTENSIONS.map((e) => `.${e}`).join(', ')} files are allowed.`
  }
  return file.size > MAX_UPLOAD_BYTES ? 'File size is too large. Limit: 10 MB.' : null
}

/**
 * Uploads files one at a time, because the API takes one file per request. A failed file stays in
 * `items` with its reason and does not stop the others; an uploaded file leaves `items`, since the
 * document list shows it from then on. The queue goes on if the user opens another page.
 */
export function useUploadQueue(kbId: string) {
  const queryClient = useQueryClient()
  const [items, setItems] = useState<UploadItem[]>([])
  const waitingRef = useRef<UploadItem[]>([])
  const runningRef = useRef(false)

  const run = useCallback(async () => {
    if (runningRef.current) return
    runningRef.current = true
    const patch = (id: number, change: Partial<UploadItem>) =>
      setItems((all) => all.map((i) => (i.id === id ? { ...i, ...change } : i)))
    for (let item = waitingRef.current.shift(); item; item = waitingRef.current.shift()) {
      const { id, file } = item
      patch(id, { state: 'uploading' })
      try {
        await documents.upload(kbId, file)
        setItems((all) => all.filter((i) => i.id !== id))
        // Not awaited: a slow list must not hold up the next file.
        void queryClient.invalidateQueries({ queryKey: ['documents', kbId] })
      } catch (e) {
        patch(id, { state: 'failed', error: e instanceof Error ? e.message : String(e) })
        // Logged out: every other file would fail the same way.
        if (e instanceof ApiError && e.status === 401) waitingRef.current = []
      }
    }
    runningRef.current = false
  }, [kbId, queryClient])

  const add = useCallback(
    (files: Iterable<File>) => {
      const added = Array.from(files, (file): UploadItem => {
        const error = rejectReason(file)
        return { id: nextId++, file, state: error ? 'failed' : 'waiting', error }
      })
      if (added.length === 0) return
      // Errors of an earlier batch go away with a new one, but not while that batch is still running.
      const keepOld = runningRef.current
      setItems((all) => [...(keepOld ? all : []), ...added])
      waitingRef.current.push(...added.filter((i) => i.state === 'waiting'))
      void run()
    },
    [run],
  )

  const dismissFailed = useCallback(() => setItems((all) => all.filter((i) => i.state !== 'failed')), [])

  return { items, add, dismissFailed }
}
