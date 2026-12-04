import type { HTMLAttributes } from 'react'
export function GlassCard({ children, className = '', ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={`glass-card ${className}`} {...props}>{children}</div>
}
