import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from 'react'

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string
  hint?: string
  error?: string
  leading?: ReactNode
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input({ label, hint, error, leading, className = '', id, ...props }, ref) {
  const generatedId = useId()
  const inputId = id || generatedId
  return (
    <div className="field">
      {label && <label className="field__label" htmlFor={inputId}>{label}</label>}
      <div className={`input-wrap ${error ? 'input-wrap--error' : ''}`}>
        {leading && <span className="input-wrap__leading">{leading}</span>}
        <input ref={ref} id={inputId} className={`input ${leading ? 'input--leading' : ''} ${className}`} aria-invalid={Boolean(error)} aria-describedby={error ? `${inputId}-error` : hint ? `${inputId}-hint` : undefined} {...props} />
      </div>
      {error && <span className="field__error" id={`${inputId}-error`}>{error}</span>}
      {!error && hint && <span className="field__hint" id={`${inputId}-hint`}>{hint}</span>}
    </div>
  )
})
