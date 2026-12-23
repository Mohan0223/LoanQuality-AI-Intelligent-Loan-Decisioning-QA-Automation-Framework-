import { ShieldCheck } from 'lucide-react'

export function Brand({ compact = false, inverse = false }: { compact?: boolean, inverse?: boolean }) {
  return (
    <span className={`brand ${inverse ? 'brand-inverse' : ''}`}>
      <span className="brand-mark"><ShieldCheck size={24} strokeWidth={1.8} aria-hidden="true" /></span>
      {!compact && <span className="brand-wordmark">LoanQuality <strong>AI</strong></span>}
    </span>
  )
}
