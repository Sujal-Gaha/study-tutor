import type { ButtonHTMLAttributes, ReactNode } from 'react'

type Variant = 'primary' | 'secondary' | 'danger'

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-indigo-600 text-white hover:bg-indigo-700',
  secondary: 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50',
  danger: 'bg-red-600 text-white hover:bg-red-700',
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  loading?: boolean
  loadingLabel?: ReactNode
}

export function Button({
  variant = 'primary',
  loading = false,
  loadingLabel = 'Working…',
  disabled,
  className = '',
  type = 'button',
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      // One disabled look for every variant: faded brand colours fell to about 2:1, and the pending
      // state needs its own words because colour alone does not say the request is running.
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:border-transparent disabled:bg-slate-200 disabled:text-slate-600 ${VARIANTS[variant]} ${className}`}
      {...rest}
    >
      {loading ? loadingLabel : children}
    </button>
  )
}
