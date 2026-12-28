// From shadcn/ui (new-york-v4 sonner), with the colour names of this app. See "UI components" in README.md.
import type { CSSProperties } from 'react'
import { Toaster as Sonner } from 'sonner'
import { CheckIcon } from '../icons'

/** Top centre: the bottom right corner has the chat Send button, and Test mode in development. */
export function Toaster() {
  return (
    <Sonner
      theme="dark"
      position="top-center"
      icons={{ success: <CheckIcon className="size-4 text-emerald-300" /> }}
      style={
        {
          '--normal-bg': 'var(--color-raised)',
          '--normal-text': 'var(--color-ink)',
          '--normal-border': 'var(--color-line)',
        } as CSSProperties
      }
    />
  )
}
