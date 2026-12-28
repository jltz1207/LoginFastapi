import { useEffect, useState } from 'react'
import { CopyIcon } from './icons'

const RESET_MS = 2000

export default function CopyButton({ text, label }: { text: string; label: string }) {
  const [result, setResult] = useState<{ message: string } | null>(null)

  useEffect(() => {
    if (!result) return
    const timer = setTimeout(() => setResult(null), RESET_MS)
    return () => clearTimeout(timer)
  }, [result])

  const copy = async () => {
    try {
      // navigator.clipboard is undefined on plain HTTP (except localhost), which also lands in catch.
      await navigator.clipboard.writeText(text)
      setResult({ message: 'Copied' })
    } catch {
      setResult({ message: 'Copy failed' })
    }
  }

  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={() => void copy()}
      className="flex shrink-0 items-center gap-1.5 rounded px-1.5 py-1 text-xs text-muted hover:bg-white/10 hover:text-ink"
    >
      <CopyIcon className="size-3.5" />
      <span role="status">{result?.message}</span>
    </button>
  )
}
