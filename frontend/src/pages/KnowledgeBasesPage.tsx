import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'
import { knowledgeBases } from '../api/endpoints'
import DeleteButton from '../components/DeleteButton'
import HeroScene from '../components/HeroScene'
import { FolderIcon } from '../components/icons'
import { Skeleton, SkeletonArea } from '../components/shadcn/skeleton'
import { Button, ErrorText } from '../components/ui'

// Card colours, repeated in list order. The text colour applies to the icon.
const TINTS = [
  'bg-[#3d2c1c] text-[#f3c99a]',
  'bg-[#1b2f4b] text-[#a9ccfa]',
  'bg-[#2d2850] text-[#c6bdfb]',
  'bg-[#143d39] text-[#9beadf]',
  'bg-[#47203a] text-[#f7b3dc]',
  'bg-[#283f1c] text-[#c0eba4]',
  'bg-[#30343b] text-[#d5d9e0]',
  'bg-[#472529] text-[#f3b6bb]',
]

const GRID = 'grid grid-cols-[repeat(auto-fill,minmax(10.5rem,1fr))] gap-x-7 gap-y-6 pr-1'

export default function KnowledgeBasesPage() {
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const listHeading = useRef<HTMLHeadingElement>(null)
  const list = useQuery({ queryKey: ['knowledgeBases'], queryFn: knowledgeBases.list })

  const create = useMutation({
    mutationFn: () => knowledgeBases.create(title.trim()),
    onSuccess: (kb) => {
      setTitle('')
      toast.success(`Created "${kb.title}"`)
      return queryClient.invalidateQueries({ queryKey: ['knowledgeBases'] })
    },
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (title.trim()) create.mutate()
  }

  return (
    <div>
      <h1 className="border-b border-line pb-3 text-xl font-bold">Knowledge bases</h1>

      <section className="relative isolate mt-3 flex min-h-[172px] flex-col items-center justify-center overflow-hidden rounded-md px-4 py-6">
        <HeroScene className="absolute inset-0 -z-10 size-full" />
        <h2 className="text-lg font-semibold">New knowledge base</h2>
        <form
          onSubmit={submit}
          className="mt-4 flex w-full max-w-[408px] gap-2 rounded-md border border-white/15 bg-white/20 p-1 backdrop-blur-md focus-within:border-white/60"
        >
          <input
            aria-label="Knowledge base title"
            placeholder="Title"
            className="min-w-0 flex-1 bg-transparent px-2 text-sm text-white outline-none placeholder:text-white/80"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
          <Button type="submit" disabled={!title.trim() || create.isPending}>Create</Button>
        </form>
        <div className="mt-2 empty:hidden"><ErrorText error={create.error} /></div>
      </section>

      <h2 ref={listHeading} tabIndex={-1} className="mt-10 mb-4 text-sm font-semibold outline-none">Your knowledge bases</h2>
      {list.isPending && (
        <SkeletonArea label="Loading knowledge bases…" className={GRID}>
          {[0, 1, 2].map((i) => <Skeleton key={i} className="h-[147px]" />)}
        </SkeletonArea>
      )}
      <ErrorText error={list.error} />
      {list.data?.length === 0 && <p className="text-sm text-muted">No knowledge bases yet.</p>}
      <ul className={GRID}>
        {list.data?.map((kb, i) => (
          <li
            key={kb.id}
            className={`flex min-h-[147px] animate-in flex-col fade-in-0 p-3.5 shadow-[3px_3px_0_var(--color-canvas),4px_4px_0_1px_#4a5162] ${TINTS[i % TINTS.length]}`}
          >
            <FolderIcon className="size-4" />
            <Link to={`/kb/${kb.id}`} className="mt-2.5 line-clamp-2 text-sm font-semibold break-words text-ink hover:underline">
              {kb.title}
            </Link>
            <span className="mt-1.5 text-xs text-ink/75">
              {kb.last_message_at ? `Last message ${new Date(kb.last_message_at).toLocaleString()}` : 'No messages'}
            </span>
            <div className="mt-auto pt-3">
              <div className="border-t border-white/25 pt-2 text-right">
                <DeleteButton
                  name={kb.title}
                  description="This permanently deletes the knowledge base, all its documents and its chat history."
                  onDelete={() => knowledgeBases.remove(kb.id)}
                  onDeleted={() => void queryClient.invalidateQueries({ queryKey: ['knowledgeBases'] })}
                  focusAfterDelete={listHeading}
                />
              </div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
