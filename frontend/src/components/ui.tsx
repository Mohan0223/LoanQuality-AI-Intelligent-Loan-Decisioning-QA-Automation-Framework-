import { useId, useState } from 'react'
import type { ButtonHTMLAttributes, HTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'
import { AlertCircle, CheckCircle2, Eye, EyeOff, Info, LoaderCircle } from 'lucide-react'

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  busy?: boolean
}

export function Button({
  variant = 'primary', busy = false, disabled, className = '', children, type = 'button', ...props
}: ButtonProps) {
  return (
    <button
      {...props}
      type={type}
      className={`button button-${variant} ${className}`}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
    >
      {busy && <LoaderCircle className="rotating" size={17} aria-hidden="true" />}
      {children}
    </button>
  )
}

export type InputProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string
  hint?: string
  error?: string
}

export function Input({ label, hint, error, id, className = '', ...props }: InputProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const description = [props['aria-describedby'], hint && `${inputId}-hint`, error && `${inputId}-error`]
    .filter(Boolean).join(' ') || undefined
  return (
    <div className={`field ${error ? 'field-invalid' : ''}`}>
      <label htmlFor={inputId}>{label}</label>
      <input
        {...props}
        id={inputId}
        className={`input ${className}`}
        aria-describedby={description}
        aria-invalid={error ? true : props['aria-invalid']}
      />
      {hint && <p id={`${inputId}-hint`} className="field-hint">{hint}</p>}
      {error && <p id={`${inputId}-error`} className="field-error" role="alert">{error}</p>}
    </div>
  )
}

export function PasswordField({ label, hint, error, id, className = '', ...props }: InputProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const [visible, setVisible] = useState(false)
  const description = [props['aria-describedby'], hint && `${inputId}-hint`, error && `${inputId}-error`]
    .filter(Boolean).join(' ') || undefined
  const ToggleIcon = visible ? EyeOff : Eye
  return (
    <div className={`field ${error ? 'field-invalid' : ''}`}>
      <label htmlFor={inputId}>{label}</label>
      <div className="password-input">
        <input
          {...props}
          id={inputId}
          type={visible ? 'text' : 'password'}
          className={`input ${className}`}
          aria-describedby={description}
          aria-invalid={error ? true : props['aria-invalid']}
        />
        <button
          className="password-toggle"
          type="button"
          aria-label={`${visible ? 'Hide' : 'Show'} ${label.toLowerCase()}`}
          aria-pressed={visible}
          aria-controls={inputId}
          onClick={() => setVisible(value => !value)}
          disabled={props.disabled}
        >
          <ToggleIcon size={19} aria-hidden="true" />
        </button>
      </div>
      {hint && <p id={`${inputId}-hint`} className="field-hint">{hint}</p>}
      {error && <p id={`${inputId}-error`} className="field-error" role="alert">{error}</p>}
    </div>
  )
}

type AlertProps = {
  children: ReactNode
  variant?: 'error' | 'success' | 'info'
  title?: string
}

export function Alert({ children, variant = 'info', title }: AlertProps) {
  const Icon = variant === 'error' ? AlertCircle : variant === 'success' ? CheckCircle2 : Info
  return (
    <div className={`alert alert-${variant}`} role={variant === 'error' ? 'alert' : variant === 'success' ? 'status' : 'note'}>
      <Icon size={20} aria-hidden="true" />
      <div>
        {title && <p className="alert-title">{title}</p>}
        <div className="alert-content">{children}</div>
      </div>
    </div>
  )
}

type CardProps = Omit<HTMLAttributes<HTMLElement>, 'title'> & {
  title?: ReactNode
  description?: ReactNode
}

export function Card({ children, className = '', title, description, ...props }: CardProps) {
  return (
    <section {...props} className={`card ${className}`}>
      {(title || description) && (
        <div className="card-header">
          {title && <h2>{title}</h2>}
          {description && <p className="body-muted">{description}</p>}
        </div>
      )}
      <div className="card-body">{children}</div>
    </section>
  )
}

export function Badge({
  children, tone = 'neutral',
}: { children: ReactNode, tone?: 'neutral' | 'success' | 'warning' | 'info' }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}

export function PageHeader({ eyebrow, title, description, action }: {
  eyebrow?: string
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="page-header">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        {description && <p className="page-description">{description}</p>}
      </div>
      {action && <div className="page-header-action">{action}</div>}
    </div>
  )
}

export function EmptyState({ title, description, children }: {
  title: string
  description: string
  children?: ReactNode
}) {
  return (
    <div className="empty-state">
      <span className="empty-state-icon"><Info size={25} aria-hidden="true" /></span>
      <h2>{title}</h2>
      <p>{description}</p>
      {children && <div className="empty-state-actions">{children}</div>}
    </div>
  )
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <span className="loading-status" role="status">
      <LoaderCircle size={22} className="rotating" aria-hidden="true" />
      <span>{label}</span>
    </span>
  )
}
