import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'

const compact = 'rounded-md px-3 py-1.5 text-sm font-medium'
const buttonStyles = {
  primary: `${compact} bg-accent text-black hover:bg-accent-hover`,
  action: 'rounded-md px-8 py-3 text-sm font-medium bg-action text-white hover:bg-action-hover',
  secondary: `${compact} border border-white/20 text-ink hover:bg-white/10`,
  light: 'rounded-full px-4 py-3 font-medium bg-white text-black hover:bg-neutral-200',
  danger: `${compact} border border-red-400/40 text-red-300 hover:bg-red-500/15`,
}

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof buttonStyles }) {
  return (
    <button
      className={`disabled:cursor-not-allowed disabled:opacity-50 aria-disabled:cursor-not-allowed aria-disabled:opacity-50 ${buttonStyles[variant]} ${className}`}
      {...props}
    />
  )
}

export function Input({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="block text-sm">
      <span className="mb-1.5 block font-medium text-ink">{label}</span>
      <input
        className="w-full rounded-md border border-line bg-canvas px-3 py-2.5 text-ink outline-none placeholder:text-muted focus:border-action-hover focus:ring-1 focus:ring-action-hover"
        {...props}
      />
    </label>
  )
}

/** Pill-shaped input of the auth pages. The label is the placeholder, and stays readable to screen readers. */
export function PillInput({
  label,
  icon,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string; icon: ReactNode }) {
  return (
    <label className="relative block">
      <span className="sr-only">{label}</span>
      <input
        placeholder={label}
        className="w-full rounded-full border-2 border-white/25 bg-transparent py-2.5 pr-12 pl-5 text-white outline-none placeholder:text-white/90 focus:border-white/70"
        {...props}
      />
      <span className="pointer-events-none absolute inset-y-0 right-5 flex items-center text-white">{icon}</span>
    </label>
  )
}

export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null
  const message = error instanceof Error ? error.message : String(error)
  return (
    <p role="alert" className="rounded-md border border-red-400/30 bg-red-950/60 px-3 py-2 text-sm text-red-200">
      {message}
    </p>
  )
}
