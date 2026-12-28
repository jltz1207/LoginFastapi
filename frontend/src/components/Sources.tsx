import { memo, useId, useState } from 'react'
import type { ChatMessage, ChatSource } from '../api/types'
import { ChevronIcon } from './icons'

const COLLAPSED_COUNT = 6

/** The chunks of one file, or one web page. */
interface SourceGroup {
  key: string
  label: string
  url: URL | null
  sources: ChatSource[]
}

/** Web results are untrusted: anything but http(s), such as javascript:, is not a link. */
function webUrl(value: string | null): URL | null {
  if (!value || !URL.canParse(value)) return null
  const url = new URL(value)
  return url.protocol === 'http:' || url.protocol === 'https:' ? url : null
}

function groupSources(sources: ChatSource[]): SourceGroup[] {
  const groups = new Map<string, SourceGroup>()
  for (const source of sources) {
    const url = webUrl(source.url)
    const key = source.document_id ?? url?.href ?? `source-${source.number}`
    const group = groups.get(key)
    if (group) {
      group.sources.push(source)
      continue
    }
    const label = source.filename ?? url?.hostname.replace(/^www\./, '') ?? `Source ${source.number}`
    groups.set(key, { key, label, url, sources: [source] })
  }
  return [...groups.values()]
}

// Module level, so React runs it only when a panel opens: the last answer sits at the bottom edge of the chat.
const reveal = (el: HTMLElement | null) => el?.scrollIntoView({ block: 'nearest' })

const chip = 'flex max-w-60 items-center gap-1.5 rounded-full border border-white/15 px-3 py-1 text-xs'
const text = 'max-h-60 overflow-y-auto text-xs leading-relaxed break-words whitespace-pre-wrap text-ink/85'

function SourceDetails({ id, group }: { id: string; group: SourceGroup }) {
  return (
    <div ref={reveal} id={id} className="animate-in space-y-3 rounded-xl border border-white/10 bg-panel p-3 fade-in-0">
      <p className="text-xs font-medium break-words text-ink">{group.label}</p>
      {group.url && (
        <a href={group.url.href} target="_blank" rel="noopener noreferrer" className="block text-xs break-all text-ink underline">
          {group.url.href}
        </a>
      )}
      {group.sources.map((source) => (
        <div key={source.number} className="border-l-2 border-white/15 pl-3">
          <p className={text}>{source.content}</p>
        </div>
      ))}
    </div>
  )
}

function SourceList({ sources }: { sources: ChatSource[] }) {
  const id = useId()
  const [openKey, setOpenKey] = useState<string | null>(null)
  const [showAll, setShowAll] = useState(false)
  const groups = groupSources(sources)
  const shown = showAll ? groups : groups.slice(0, COLLAPSED_COUNT)
  const open = groups.find((g) => g.key === openKey)

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="px-1 text-xs text-muted">Sources</span>
        {shown.map((group) => {
          const label = (
            <>
              <span className="min-w-0 truncate">{group.label}</span>
              {group.sources.length > 1 && <span className="shrink-0 text-muted">×{group.sources.length}</span>}
            </>
          )
          // METADATA lists documents without any text, so there is nothing to open.
          if (!group.url && group.sources.every((s) => !s.content)) {
            return <span key={group.key} title={group.label} className={`${chip} text-ink/85`}>{label}</span>
          }
          const isOpen = group.key === openKey
          return (
            <button
              key={group.key}
              type="button"
              title={group.label}
              aria-expanded={isOpen}
              aria-controls={isOpen ? id : undefined}
              className={`${chip} text-ink hover:bg-white/10 ${isOpen ? 'bg-white/10' : ''}`}
              onClick={() => setOpenKey(isOpen ? null : group.key)}
            >
              {label}
              <ChevronIcon className={`size-3 ${isOpen ? 'rotate-180' : ''}`} />
            </button>
          )
        })}
        {shown.length < groups.length && (
          <button type="button" className="px-1 text-xs text-muted underline hover:text-ink" onClick={() => setShowAll(true)}>
            {groups.length - shown.length} more
          </button>
        )}
      </div>
      {open && <SourceDetails key={open.key} id={id} group={open} />}
    </div>
  )
}

/** What the LLM was given to answer with. That is not proof that the answer used all of it. */
export default memo(function Sources({ sources }: { sources: ChatMessage['sources'] }) {
  if (!sources?.length) return null
  if (typeof sources !== 'string') return <SourceList sources={sources} />
  // Older messages: one string that cannot be split reliably, because a chunk can contain "Document 2:" itself.
  return (
    <details className="text-xs text-muted">
      <summary className="cursor-pointer px-1 hover:text-ink">Sources</summary>
      <p className={`mt-2 rounded-xl border border-white/10 bg-panel p-3 ${text}`}>{sources}</p>
    </details>
  )
})
