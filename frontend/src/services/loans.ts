import { request } from './api'

export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface Product {
  id: string; code: string; name: string; description: string; version: number; status: string
  minimum_amount: string; maximum_amount: string; annual_interest_rate: string
  minimum_tenure_months: number; maximum_tenure_months: number; minimum_credit_score: number
  required_document_types: string[]; currency: 'INR'
}
export interface ApplicantProfile {
  id: string | null; row_version: number; full_name: string; email: string
  date_of_birth: string | null; employment_type: string | null; employment_months: number | null
  synthetic_phone: string | null; synthetic_address_reference: string | null
}
export interface Finances {
  monthly_income: string | null; existing_monthly_debt: string | null
  monthly_expenses: string | null; declared_credit_score: number | null
}
export interface ManualResolution {
  id: string; prior_decision_id: string; policy_id: string; outcome: 'APPROVED' | 'REJECTED'
  reason_code: string; resolved_at: string; disclaimer: string
}
export interface Loan {
  id: string; application_number: string; status: string; row_version: number
  loan_product: Product | null; applicant_profile: ApplicantProfile; financial_profile: Finances
  requested_amount: string | null; tenure_months: number | null; purpose: string | null
  synthetic_kyc_reference: string | null; submitted_at: string | null
  created_at: string; updated_at: string; assessment_available: boolean
  manual_resolution?: ManualResolution | null
  assessment?: { id: string; outcome: string; reason_codes: string[]; policy_version: number; policy_checksum: string; algorithm_version: string; evaluated_at: string; disclaimer: string; assessed_values?: { mock_credit_score: number | null; mock_monthly_income: string | null; declared_existing_debt: string | null; monthly_payment: string | null; projected_dti_exact: { numerator: string; denominator: string } | null; kyc_status: string } } | null
  submission_snapshot: Record<string, unknown> | null
}
export interface HistoryItem {
  id: string; from_status: string | null; to_status: string; actor_id: string | null
  reason_code: string; reason_text: string | null; occurred_at: string; request_id: string
}
export interface Validation { valid: boolean; errors: { field: string; code: string; message: string }[] }
export type ProfilePatch = Partial<Omit<ApplicantProfile, 'id' | 'row_version' | 'full_name' | 'email'>>
export interface DraftPatch {
  loan_product_id?: string | null; requested_amount?: string | null; tenure_months?: number | null
  purpose?: string | null; financial_profile?: Partial<Finances>; synthetic_kyc_reference?: string | null
}
const secured = { authenticated: true }
const revision = (version: number) => ({ authenticated: true, headers: { 'If-Match': `"${version}"` } })
export const getProducts = () => request<Page<Product>>('GET', '/api/v1/products?page_size=100', undefined, secured)
export const getApplicantProfile = () => request<ApplicantProfile>('GET', '/api/v1/applicants/me', undefined, secured)
export const saveApplicantProfile = (body: ProfilePatch, version: number) => request<ApplicantProfile>('PATCH', '/api/v1/applicants/me', body, revision(version))
export function listLoans(page = 1, pageSize = 10, status = '', search = '') {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  if (status) query.set('status', status)
  if (search.trim()) query.set('search', search.trim())
  return request<Page<Loan>>('GET', `/api/v1/loans?${query}`, undefined, secured)
}
export const getLoan = (id: string) => request<Loan>('GET', `/api/v1/loans/${encodeURIComponent(id)}`, undefined, secured)
export const createLoan = (productId: string | null, key: string) => request<Loan>('POST', '/api/v1/loans', { loan_product_id: productId }, { authenticated: true, headers: { 'Idempotency-Key': key } })
export const saveLoan = (id: string, body: DraftPatch, version: number) => request<Loan>('PATCH', `/api/v1/loans/${encodeURIComponent(id)}`, body, revision(version))
export const validateLoan = (id: string) => request<Validation>('POST', `/api/v1/loans/${encodeURIComponent(id)}/validate`, {}, secured)
export const submitLoan = (id: string, version: number, key: string) => request<Loan>('POST', `/api/v1/loans/${encodeURIComponent(id)}/submit-assessment`, { accepted_demo_terms: true }, { authenticated: true, headers: { 'If-Match': `"${version}"`, 'Idempotency-Key': key } })
export const withdrawLoan = (id: string, reason: string, version: number) => request<Loan>('POST', `/api/v1/loans/${encodeURIComponent(id)}/withdraw`, { reason }, revision(version))
export const getHistory = (id: string, page = 1) => request<Page<HistoryItem>>('GET', `/api/v1/loans/${encodeURIComponent(id)}/history?page=${page}&page_size=20`, undefined, secured)

/** Format declared decimal strings without binary floating-point rounding. */
export function inr(value: string | null | undefined): string {
  if (value == null) return 'Not provided'
  if (!/^\d+(?:\.\d{1,2})?$/.test(value)) return 'Not available'
  const [whole, fraction = '00'] = value.split('.')
  return `₹${new Intl.NumberFormat('en-IN').format(BigInt(whole))}.${fraction.padEnd(2, '0')}`
}

export function dtiPercent(value: { numerator: string; denominator: string } | null): string {
  if (!value || !/^\d+$/.test(value.numerator) || !/^\d+$/.test(value.denominator)) return 'Not available'
  const numerator = BigInt(value.numerator), denominator = BigInt(value.denominator)
  if (denominator === 0n) return 'Not available'
  const cents = (numerator * 200n + denominator) / (2n * denominator)
  return `${new Intl.NumberFormat('en-IN').format(cents / 100n)}.${(cents % 100n).toString().padStart(2, '0')}%`
}
