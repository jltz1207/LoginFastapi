import { useEffect, useRef, useState } from 'react'

const hasFiles = (e: DragEvent) => e.dataTransfer?.types.includes('Files') ?? false

/**
 * Accepts files dropped on the element of `zoneRef`. It listens on the window for two reasons: the
 * zone can be shown as soon as files are dragged over the page, and a file dropped beside the zone
 * does not make the browser open it in place of the app.
 */
export function useFileDrop<T extends HTMLElement>(onFiles: (files: File[]) => void) {
  const zoneRef = useRef<T>(null)
  /** page: files are over the page but not over the zone */
  const [drag, setDrag] = useState<'none' | 'page' | 'zone'>('none')

  useEffect(() => {
    const inZone = (e: DragEvent) => zoneRef.current?.contains(e.target as Node) ?? false
    const onDragOver = (e: DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      const over = inZone(e)
      e.dataTransfer!.dropEffect = over ? 'copy' : 'none'
      setDrag(over ? 'zone' : 'page')
    }
    const onDragLeave = (e: DragEvent) => {
      // null: the drag left the window or was cancelled, rather than moved to another element
      if (e.relatedTarget === null) setDrag('none')
    }
    const onDrop = (e: DragEvent) => {
      setDrag('none')
      if (!hasFiles(e)) return
      e.preventDefault()
      if (inZone(e)) onFiles(Array.from(e.dataTransfer!.files))
    }
    window.addEventListener('dragover', onDragOver)
    window.addEventListener('dragleave', onDragLeave)
    window.addEventListener('drop', onDrop)
    return () => {
      window.removeEventListener('dragover', onDragOver)
      window.removeEventListener('dragleave', onDragLeave)
      window.removeEventListener('drop', onDrop)
    }
  }, [onFiles])

  return { zoneRef, drag }
}
