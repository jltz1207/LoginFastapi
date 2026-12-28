// From shadcn/ui (new-york-v4 skeleton), with the colour names of this app. See "UI components" in README.md.
import type { ReactNode } from 'react'

export function Skeleton({ className }: { className: string }) {
  return <div className={`animate-pulse rounded-md bg-white/10 ${className}`} />
}

/** Wraps the placeholders of one loading area: screen readers get `label` instead of the empty boxes. */
export function SkeletonArea({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <div role="status">
      <span className="sr-only">{label}</span>
      <div aria-hidden="true" className={className}>{children}</div>
    </div>
  )
}
