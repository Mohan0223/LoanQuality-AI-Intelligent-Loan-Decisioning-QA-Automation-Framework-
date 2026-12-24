import { request } from './api'
import type { Loan, Page, ManualResolution } from './loans'

export type ReviewStatus = 'MANUAL_REVIEW' | 'APPROVED' | 'REJECTED' | 'WITHDRAWN'
export type EventKind = 'COMMENT' | 'EVIDENCE_REQUEST' | 'RECOMMENDATION'
export interface ReviewSummary { application_id: string; application_number: string; status: ReviewStatus; row_version: number }
export interface ReviewDetail {
  application: { id: string; application_number: string; status: ReviewStatus; row_version: number }
  decision: Loan['assessment']; policy_id: string | null
  override_grant: { id: string; expires_at: string } | null
  resolution: (ManualResolution & { internal_reason: string; reviewer_id: string; grant_id: string }) | null
}
export interface ReviewEvent {
  id: string; kind: EventKind; internal_text: string; actor_id: string
  recommended_outcome: 'APPROVED' | 'REJECTED' | null; requested_document_type: string | null
  previous_version: number; next_version: number; created_at: string
}
export interface EventInput { kind: EventKind; internal_text: string; recommended_outcome?: 'APPROVED' | 'REJECTED'; requested_document_type?: string }
export interface ResolutionInput { prior_decision_id: string; policy_id: string; outcome: 'APPROVED' | 'REJECTED'; internal_reason: string }
export interface EvidenceAcceptanceInput { submission_id: string; verification_id: string; internal_reason: string }
export interface EvidenceRequest { id: string; document_type: string; public_instruction: string; status: string; expires_at: string; submission_id: string | null; submission_status: string | null; verification_id: string | null; verification_status: string | null; verification_valid_until: string | null }
const secured = { authenticated: true }
const revision = (version: number) => ({ authenticated: true, headers: { 'If-Match': `"${version}"` } })
const resource = (id: string) => `/api/v1/reviews/${encodeURIComponent(id)}`
export const listReviews = (page = 1, status: ReviewStatus = 'MANUAL_REVIEW') => request<Page<ReviewSummary>>('GET', `/api/v1/reviews?${new URLSearchParams({ page: String(page), page_size: '10', status })}`, undefined, secured)
export const getReview = (id: string) => request<ReviewDetail>('GET', resource(id), undefined, secured)
export const getEvents = (id: string, page = 1) => request<Page<ReviewEvent> & { row_version: number }>('GET', `${resource(id)}/events?page=${page}&page_size=20`, undefined, secured)
export const recordEvent = (id: string, version: number, body: EventInput) => request<{ event: ReviewEvent; row_version: number }>('POST', `${resource(id)}/events`, body, revision(version))
export const resolveReview = (id: string, version: number, body: ResolutionInput) => request<{ status: string; row_version: number; manual_resolution: ManualResolution }>('POST', `${resource(id)}/resolve`, body, revision(version))
export const acceptEvidence = (applicationId: string, requestId: string, version: number, body: EvidenceAcceptanceInput) => request<{ data: { acceptance_id: string; request_id: string; row_version: number } }>('POST', `/api/v1/loans/${encodeURIComponent(applicationId)}/evidence-requests/${encodeURIComponent(requestId)}/acceptance`, body, revision(version))
export const getEvidenceRequests = (id: string) => request<{ items: EvidenceRequest[]; row_version: number }>('GET', `/api/v1/reviews/${encodeURIComponent(id)}/evidence-requests`, undefined, secured)

export interface AdministrativeCase { application_id: string; application_number: string; row_version: number; reviewer_id: string | null; reviewer_name: string | null; grant_id: string | null; grant_expires_at: string | null }
export interface EligibleReviewer { id: string; full_name: string; email: string; roles: string[] }
export const listAdministrativeCases = (page = 1, applicationId?: string) => request<Page<AdministrativeCase>>('GET', `${resource('administration')}/cases?${new URLSearchParams({ page: String(page), page_size: '10', ...(applicationId ? { application_id: applicationId } : {}) })}`, undefined, secured)
export const listEligibleReviewers = (id: string, page = 1) => request<Page<EligibleReviewer>>('GET', `${resource('administration')}/cases/${encodeURIComponent(id)}/reviewers?page=${page}&page_size=20`, undefined, secured)
export const assignReviewer = (item: AdministrativeCase, reviewerId: string) => request('PUT', `${resource(item.application_id)}/assignment`, { reviewer_id: reviewerId, replace: item.reviewer_id !== null, expected_reviewer_id: item.reviewer_id }, secured)
export const grantOverride = (item: AdministrativeCase, hours: number) => request('POST', `${resource(item.application_id)}/override-grants`, { reviewer_id: item.reviewer_id, hours, expected_grant_id: item.grant_id }, secured)
export const revokeOverride = (item: AdministrativeCase) => request('POST', `${resource(item.application_id)}/override-grants/${encodeURIComponent(item.grant_id || '')}/revoke`, {}, secured)
