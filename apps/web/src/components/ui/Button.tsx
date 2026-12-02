import type { ComponentProps, ReactNode } from 'react'

type Variant = 'primary' | 'secondary' | 'danger'

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-primary text-primary-foreground hover:bg-primary/90',
  secondary: 'border border-muted-foreground bg-card text-foreground hover:bg-accent',
  danger: 'bg-destructive text-destructive-foreground hover:bg-destructive/90',
}

interface ButtonProps extends ComponentProps<'button'> {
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
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:cursor-not-allowed disabled:border-transparent disabled:bg-muted disabled:text-muted-foreground ${VARIANTS[variant]} ${className}`}
      {...rest}
    >
      {loading ? loadingLabel : children}
    </button>
  )
}
