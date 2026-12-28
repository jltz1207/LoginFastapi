import { useMutation } from '@tanstack/react-query'
import { useRef, useState, type RefObject } from 'react'
import { toast } from 'sonner'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
  AlertDialogTrigger,
} from './shadcn/alert-dialog'
import { Button, ErrorText } from './ui'

/** A Delete button that asks first. The dialog stays open while deleting, and shows the error if that fails. */
export default function DeleteButton({
  name,
  description,
  onDelete,
  onDeleted,
  focusAfterDelete,
  disabled,
  title,
}: {
  name: string
  /** What will be deleted */
  description: string
  onDelete: () => Promise<unknown>
  onDeleted: () => void
  /** Gets the focus after a deletion, because this button is about to disappear */
  focusAfterDelete: RefObject<HTMLElement | null>
  disabled?: boolean
  title?: string
}) {
  const [open, setOpen] = useState(false)
  const deletedRef = useRef(false)
  const remove = useMutation({
    mutationFn: onDelete,
    onSuccess: () => {
      deletedRef.current = true
      setOpen(false)
      toast.success(`Deleted "${name}"`)
      onDeleted()
    },
  })

  const changeOpen = (next: boolean) => {
    if (remove.isPending) return
    if (next) remove.reset()
    setOpen(next)
  }

  return (
    <AlertDialog open={open} onOpenChange={changeOpen}>
      <AlertDialogTrigger asChild>
        <Button
          variant="danger"
          className="!px-2 !py-0.5 !text-xs"
          aria-label={`Delete ${name}`}
          disabled={disabled}
          title={title}
        >
          Delete
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent
        onCloseAutoFocus={(e) => {
          if (!deletedRef.current) return
          e.preventDefault()
          focusAfterDelete.current?.focus()
        }}
      >
        <AlertDialogTitle>Delete “{name}”?</AlertDialogTitle>
        <AlertDialogDescription>{description}</AlertDialogDescription>
        <ErrorText error={remove.error} />
        <AlertDialogFooter>
          <AlertDialogCancel asChild>
            <Button variant="secondary" disabled={remove.isPending}>Cancel</Button>
          </AlertDialogCancel>
          {/* aria-disabled, not disabled: a disabled button would drop the keyboard focus out of the dialog. */}
          <Button
            variant="danger"
            aria-disabled={remove.isPending}
            onClick={() => !remove.isPending && remove.mutate()}
          >
            {remove.isPending ? 'Deleting…' : 'Delete'}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
