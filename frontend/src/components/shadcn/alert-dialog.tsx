// From shadcn/ui (new-york-v4 alert-dialog), with the colour names of this app. See "UI components" in README.md.
import { AlertDialog as AlertDialogPrimitive } from 'radix-ui'
import type { ComponentProps } from 'react'

export const AlertDialog = AlertDialogPrimitive.Root
export const AlertDialogTrigger = AlertDialogPrimitive.Trigger
export const AlertDialogCancel = AlertDialogPrimitive.Cancel

export function AlertDialogContent(props: Omit<ComponentProps<typeof AlertDialogPrimitive.Content>, 'className'>) {
  return (
    <AlertDialogPrimitive.Portal>
      <AlertDialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/60 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
      <AlertDialogPrimitive.Content
        className="fixed top-1/2 left-1/2 z-50 grid max-h-[calc(100dvh-2rem)] w-full max-w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 gap-4 overflow-y-auto rounded-lg border border-line bg-surface p-6 shadow-lg duration-200 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95 sm:max-w-lg"
        {...props}
      />
    </AlertDialogPrimitive.Portal>
  )
}

export function AlertDialogFooter(props: Omit<ComponentProps<'div'>, 'className'>) {
  return <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end" {...props} />
}

export function AlertDialogTitle(props: Omit<ComponentProps<typeof AlertDialogPrimitive.Title>, 'className'>) {
  return <AlertDialogPrimitive.Title className="min-w-0 text-lg font-semibold break-words" {...props} />
}

export function AlertDialogDescription(props: Omit<ComponentProps<typeof AlertDialogPrimitive.Description>, 'className'>) {
  return <AlertDialogPrimitive.Description className="text-sm text-muted" {...props} />
}
