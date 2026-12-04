import type { HTMLAttributes } from 'react'
type BadgeTone = 'neutral' | 'orange' | 'amber' | 'emerald' | 'red' | 'blue'
export function Badge({ tone = 'neutral', children, className = '', ...props }: HTMLAttributes<HTMLSpanElement> & { tone?: BadgeTone }) {
  return <span className={`badge badge--${tone} ${className}`} {...props}>{children}</span>
}
