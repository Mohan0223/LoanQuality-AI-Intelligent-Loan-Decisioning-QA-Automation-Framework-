import { downloadAttachment, request } from './api'
import type { Page } from './loans'

export type DocumentType = 'SYNTHETIC_IDENTITY' | 'MOCK_PAN' | 'ADDRESS_PROOF' | 'INCOME_PROOF' | 'EMPLOYMENT_PROOF'
export type DocumentFormat = 'pdf' | 'png' | 'jpeg'
export type KycStatus = 'NOT_SUBMITTED' | 'PENDING' | 'VERIFIED' | 'FAILED' | 'EXPIRED' | 'MANUAL_REVIEW' | 'SERVICE_UNAVAILABLE'
export interface DocumentMetadata {
  document_type: DocumentType
  format: DocumentFormat
  synthetic_identity_reference: string
  expires_on: string
}
export interface KycDocument extends DocumentMetadata {
  id: string
  application_id: string
  media_type: string
  download_name: string
  size_bytes: number
  sha256: string
  created_at: string
  is_current: boolean
  is_expired: boolean
  content_available: boolean
}
export interface ProviderAttempt {
  number: number
  outcome: string
  code: string
  http_status: number | null
  duration_ms: number
}
export interface Verification {
  id: string
  status: KycStatus
  reason_codes: string[]
  provider_reference: string | null
  provider_version: string | null
  created_at?: string
  completed_at: string | null
  attempt_count: number
  attempts: ProviderAttempt[]
}
export interface KycCase {
  application_id: string
  loan_status: string
  row_version: number
  evidence_version: number
  status: KycStatus
  recorded_status: KycStatus
  current_verification: Verification | null
  documents: { items: KycDocument[]; total: number }
  required_document_types: DocumentType[]
  missing_document_types: DocumentType[]
  assessment_available: false
  capabilities: { can_upload: boolean; can_verify: boolean; can_retry: boolean }
  limits: { max_file_bytes: number; allowed_formats: DocumentFormat[]; max_documents: number }
  default_identity_reference: string
  default_expires_on: string
}
export interface KycMutation {
  case: KycCase
  document: KycDocument | null
  verification: Verification | null
}

const secured = { authenticated: true }
const root = (applicationId: string) => `/api/v1/kyc/${encodeURIComponent(applicationId)}`
const params = (metadata: DocumentMetadata) => new URLSearchParams({ ...metadata })
const revision = (version: number, key: string) => ({ authenticated: true, headers: { 'If-Match': `"${version}"`, 'Idempotency-Key': key } })

export const getCase = (applicationId: string) => request<KycCase>('GET', `${root(applicationId)}/status`, undefined, secured)
export const getDocuments = (applicationId: string, page = 1) => request<Page<KycDocument>>('GET', `${root(applicationId)}/documents?page=${page}&page_size=20`, undefined, secured)
export const getVerifications = (applicationId: string, page = 1) => request<Page<Verification>>('GET', `${root(applicationId)}/verifications?page=${page}&page_size=20`, undefined, secured)

export function downloadTemplate(applicationId: string, metadata: DocumentMetadata) {
  const path = `${root(applicationId)}/templates/${metadata.document_type}?${params(metadata)}`
  return downloadAttachment(path)
}

export function downloadDocument(applicationId: string, documentId: string) {
  return downloadAttachment(`${root(applicationId)}/documents/${encodeURIComponent(documentId)}`)
}

export function uploadDocument(applicationId: string, metadata: DocumentMetadata, file: File, version: number, key: string) {
  const options = revision(version, key)
  return request<KycMutation>('POST', `${root(applicationId)}/documents?${params(metadata)}`, file, {
    ...options, headers: { ...options.headers, 'Content-Type': file.type || 'application/octet-stream', 'X-File-Name': file.name },
  })
}

export function verify(applicationId: string, version: number, key: string, retry = false) {
  return request<KycMutation>('POST', `${root(applicationId)}/${retry ? 'retry' : 'verify'}`, {}, revision(version, key))
}
