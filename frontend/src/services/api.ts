import axios from 'axios'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 6000,
  withCredentials: true,
})

export interface Envelope<T> {
  data: T
  request_id: string
}

export interface Readiness {
  status: 'ready'
  database: 'connected'
}

export interface ApplicationVersion {
  app_name: string
  version: string
  environment: string
}

interface ErrorEnvelope {
  error?: { code?: unknown }
  request_id?: unknown
}

interface CsrfResponse {
  csrf_token: string
  requires_reauthentication: boolean
}

const messages: Record<string, string> = {
  review_configuration_conflict: 'Assignment or override authority changed. Reload configuration before another action.',
  review_forbidden: 'Your current review permissions do not allow this action.',
  override_grant_required: 'Final resolution requires a current scoped override grant. Reload the review.',
  review_state_conflict: 'The review changed or closed. Reload it and check the current history before another action.',
  current_verified_kyc_required: 'Approval requires current verified synthetic KYC matching the assessment. Review the evidence before proceeding.',
  assessment_unavailable: 'The mock assessment could not complete. Review the recorded application status before assigned recovery.',
  evaluation_in_progress: 'An assessment is already recorded as active. Reload the application before another action.',
  execution_claim_expired: 'This assessment claim expired. An assigned evaluator can inspect recovery.',
  policy_unavailable: 'A validated policy is unavailable. Your draft is preserved.',
  policy_version_conflict: 'The policy version changed. Reload before publishing.',
  invalid_credentials: 'Check your email and password. Your email must be verified before signing in.',
  unauthenticated: 'Your session has ended. Sign in again to continue.',
  reauthentication_required: 'Sign in again to restore your session security check.',
  session_renewed: 'Your session was renewed. Please try this action again.',
  csrf_rejected: 'The security check changed. Please try again, or sign in again if it continues.',
  forbidden: 'Your account does not have permission to perform this action.',
  not_found: 'This record could not be found or is outside your permitted access.',
  registration_unavailable: 'This account could not be created. Try signing in or resetting your password.',
  invalid_token: 'This code is invalid or expired. Request a new code and try again.',
  validation_error: 'Check the form fields and try again.',
  rate_limited: 'Too many attempts. Please wait before trying again.',
  storage_unavailable: 'The service is temporarily unavailable. Check the connection and try again.',
  reference_data_unavailable: 'Account setup is temporarily unavailable. Please try again later.',
  DATABASE_UNAVAILABLE: 'The database connection is unavailable. Check the local services and try again.',
  request_timeout: 'The service took too long to respond. Check the connection before trying again.',
  network_unavailable: 'The service could not be reached. Check the local services and try again.',
  invalid_response: 'The service returned an unexpected response. Please try again later.',
  INTERNAL_ERROR: 'The request could not be completed. Please try again later.',
  revision_required: 'Reload the current application before saving changes.',
  invalid_revision: 'The application revision is invalid. Reload it before trying again.',
  revision_conflict: 'This record changed in another session. Reload it and review your changes.',
  stale_revision: 'This record changed in another session. Reload it and review your changes.',
  idempotency_key_required: 'A request reference is required. Reload the page before trying again.',
  invalid_idempotency_key: 'The request reference is invalid. Reload the page before trying again.',
  idempotency_conflict: 'This request reference was already used for different data. Review the application before continuing.',
  invalid_transition: 'This action is not available in the current application state.',
  invalid_state: 'This action is not available in the current application state.',
  incomplete_application: 'Complete the required application fields and validate again.',
  incomplete_calculation: 'Save the product, amount, tenure and all financial fields before calculating.',
  calculation_unavailable: 'The saved calculation is unavailable. Reload the application and try again.',
  invalid_installment: 'Choose an installment between zero and this loan’s tenure.',
  invalid_filter: 'Choose a supported application status and try again.',
  invalid_pagination: 'Reload the list and choose a valid page.',
  product_unavailable: 'This product version is no longer available. Select a current product before submitting.',
  kyc_provider_unavailable: 'The synthetic verification service could not complete the check. Review the status before retrying.',
  verification_in_progress: 'A verification is already in progress. Reload the case before trying again.',
  kyc_verification_in_progress: 'A verification is already in progress. Reload the case before trying again.',
  stale_verification: 'The evidence changed during verification. Reload the case and request a new check.',
  verification_stale: 'The evidence changed during verification. Reload the case and request a new check.',
  synthetic_template_required: 'Upload the unchanged synthetic template generated for this application and these document details.',
  unsupported_document_type: 'Choose a generated PDF, PNG or JPEG document with the matching file type.',
  document_too_large: 'This document exceeds the configured upload size limit.',
  empty_document: 'Choose a generated document that contains data.',
  invalid_filename: 'Use the generated synthetic document filename without paths or special characters.',
  invalid_upload: 'The document upload was invalid. Choose the generated file and try again.',
  upload_timeout: 'The upload did not complete in time. Reload the case to check whether it was saved.',
  upload_interrupted: 'The upload was interrupted. Reload the case before starting another upload.',
  duplicate_document: 'This generated document is already recorded. Review the current evidence.',
  document_expired: 'This document has expired. Generate and upload replacement synthetic evidence.',
  document_unavailable: 'The document content is no longer available. Review its retained metadata.',
  document_purged: 'The document content has been removed under retention. Its metadata remains recorded.',
  document_limit_reached: 'This application has reached its configured document limit.',
  kyc_document_limit: 'This application has reached its configured document limit.',
}

/** Public errors contain only safe metadata, never an Axios request or its payload. */
export class ApiError extends Error {
  readonly code: string
  readonly status: number
  readonly requestId?: string
  readonly retryAfter?: number

  constructor(code: string, status: number, requestId?: string, retryAfter?: number) {
    super(Object.hasOwn(messages, code) ? messages[code] : messages.INTERNAL_ERROR)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.requestId = requestId
    this.retryAfter = retryAfter
  }
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.code === 'rate_limited' && error.retryAfter) {
    const minutes = Math.ceil(error.retryAfter / 60)
    return `Too many attempts. Try again in ${minutes} minute${minutes === 1 ? '' : 's'}.`
  }
  return error instanceof ApiError ? error.message : messages.INTERNAL_ERROR
}

function safeError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  if (!axios.isAxiosError<ErrorEnvelope>(error)) return new ApiError('INTERNAL_ERROR', 0)
  const status = error.response?.status ?? 0
  const code = error.response?.data?.error?.code
  const suppliedId = error.response?.data?.request_id
  const requestId = typeof suppliedId === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(suppliedId)
    ? suppliedId : undefined
  const seconds = Number(error.response?.headers['retry-after'])
  const retryAfter = Number.isFinite(seconds) && seconds > 0 ? Math.min(seconds, 86400) : undefined
  if (status === 0) {
    return new ApiError(error.code === 'ECONNABORTED' ? 'request_timeout' : 'network_unavailable', 0)
  }
  return new ApiError(typeof code === 'string' && Object.hasOwn(messages, code) ? code : 'INTERNAL_ERROR', status, requestId, retryAfter)
}

async function raw<T>(method: string, path: string, body?: unknown, csrf?: string, headers?: Record<string, string>): Promise<T> {
  try {
    const response = await api.request<Envelope<T>>({
      method,
      url: path,
      data: body,
      headers: { ...headers, ...(csrf ? { 'X-CSRF-Token': csrf } : {}) },
    })
    if (response.status === 204) return undefined as T
    if (!response.data || !('data' in response.data)) throw new ApiError('invalid_response', response.status)
    return response.data.data
  } catch (error: unknown) {
    throw safeError(error)
  }
}

async function csrfForRequest(bound: boolean): Promise<string> {
  // The cookie's /api/v1 path is intentionally not readable on frontend page paths.
  // Keep only the CSRF response value in this request's memory, never persistent storage.
  const result = await raw<CsrfResponse>('GET', '/api/v1/auth/csrf')
  if (typeof result.csrf_token !== 'string') throw new ApiError('invalid_response', 200)
  if (bound && result.requires_reauthentication) throw new ApiError('reauthentication_required', 401)
  return result.csrf_token
}

let localQueue: Promise<void> = Promise.resolve()

async function withCookieLock<T>(operation: () => Promise<T>): Promise<T> {
  if (typeof navigator !== 'undefined' && navigator.locks) {
    // Cookies are shared by tabs. Serialize their CSRF read plus unsafe request,
    // including refresh, so another tab cannot reuse the old refresh credential.
    return navigator.locks.request('loanquality-cookie-session', operation)
  }
  // A per-tab queue is the fallback on browsers without the Web Locks API.
  const previous = localQueue
  let release!: () => void
  localQueue = new Promise<void>((resolve) => { release = resolve })
  await previous
  try {
    return await operation()
  } finally {
    release()
  }
}

function sessionExpired(): void {
  window.dispatchEvent(new Event('loanquality:session-expired'))
}

let refreshFlight: Promise<void> | null = null

async function recoverSession(): Promise<void> {
  if (refreshFlight) return refreshFlight
  refreshFlight = withCookieLock(async () => {
    // Another request/tab may already have refreshed while this one waited.
    try {
      await raw<unknown>('GET', '/api/v1/auth/me')
      return
    } catch (error: unknown) {
      if (!(error instanceof ApiError) || error.status !== 401) throw error
    }
    const csrf = await csrfForRequest(true)
    await raw<unknown>('POST', '/api/v1/auth/refresh', {}, csrf)
  }).catch((error: unknown) => {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) sessionExpired()
    throw error
  }).finally(() => { refreshFlight = null })
  return refreshFlight
}

async function ensureAuthenticated(): Promise<void> {
  try {
    await raw<unknown>('GET', '/api/v1/auth/me')
  } catch (error: unknown) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error
    await recoverSession()
  }
}

export async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  options: { authenticated?: boolean; headers?: Record<string, string> } = {},
): Promise<T> {
  const verb = method.toUpperCase()
  const unsafe = !['GET', 'HEAD', 'OPTIONS'].includes(verb)
  if (unsafe && options.authenticated) await ensureAuthenticated()
  try {
    if (unsafe) {
      return await withCookieLock(async () => {
        const csrf = await csrfForRequest(Boolean(options.authenticated))
        return raw<T>(verb, path, body, csrf, options.headers)
      })
    }
    return await raw<T>(verb, path, body, undefined, options.headers)
  } catch (error: unknown) {
    if (!(error instanceof ApiError) || error.status !== 401 || !options.authenticated) throw error
    if (error.code === 'reauthentication_required') {
      sessionExpired()
      throw error
    }
    // A wrong current password is a credential check, not an expired access cookie.
    if (error.code !== 'unauthenticated') throw error
    await recoverSession()
    if (verb === 'GET') {
      try {
        return await raw<T>(verb, path, body, undefined, options.headers)
      } catch (retryError: unknown) {
        if (retryError instanceof ApiError && retryError.status === 401) sessionExpired()
        throw retryError
      }
    }
    // A server might have committed a mutation before a transport/auth failure.
    // Let the user review and submit again; never replay unsafe requests silently.
    throw new ApiError('session_renewed', 401, error.requestId)
  }
}

export interface PrivateAttachment {
  blob: Blob
  filename: string
}

async function attachmentError(error: unknown): Promise<ApiError> {
  if (!axios.isAxiosError<Blob>(error) || !(error.response?.data instanceof Blob)) return safeError(error)
  const status = error.response.status
  const body = error.response.data
  if (body.size <= 8192 && body.type.split(';')[0] === 'application/json') {
    try {
      const parsed: unknown = JSON.parse(await body.text())
      if (parsed && typeof parsed === 'object') {
        const data = parsed as ErrorEnvelope
        const code = data.error?.code
        const requestId = typeof data.request_id === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(data.request_id)
          ? data.request_id : undefined
        return new ApiError(typeof code === 'string' ? code : 'invalid_response', status, requestId)
      }
    } catch { /* A malformed download error must not expose its response body. */ }
  }
  return new ApiError('invalid_response', status)
}

async function attachment(path: string): Promise<PrivateAttachment> {
  try {
    const response = await api.get<Blob>(path, { responseType: 'blob' })
    const contentType = String(response.headers['content-type'] || '').split(';')[0].toLowerCase()
    const disposition = String(response.headers['content-disposition'] || '')
    const match = /^attachment;\s*filename="([A-Za-z0-9][A-Za-z0-9._-]{0,119})"$/i.exec(disposition)
    if (!(response.data instanceof Blob) || !['application/pdf', 'image/png', 'image/jpeg'].includes(contentType)
      || response.data.size === 0 || response.data.size > 10 * 1024 * 1024 || !match || match[1].includes('..')) {
      throw new ApiError('invalid_response', response.status)
    }
    return { blob: response.data, filename: match[1] }
  } catch (error: unknown) { throw await attachmentError(error) }
}

/** Private GET only: keep cookie recovery and never publish a permanent file URL. */
export async function downloadAttachment(path: string): Promise<PrivateAttachment> {
  if (!path.startsWith('/api/v1/') || path.includes('\\')) throw new ApiError('invalid_response', 0)
  try { return await attachment(path) }
  catch (error: unknown) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error
    if (error.code === 'reauthentication_required') { sessionExpired(); throw error }
    if (error.code !== 'unauthenticated') throw error
    await recoverSession()
    try { return await attachment(path) }
    catch (retryError: unknown) {
      if (retryError instanceof ApiError && retryError.status === 401) sessionExpired()
      throw retryError
    }
  }
}

export function saveAttachment(download: PrivateAttachment): void {
  const objectUrl = URL.createObjectURL(download.blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = download.filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
}

export function announceSessionChange(): void {
  if (typeof BroadcastChannel === 'undefined') return
  try {
    const channel = new BroadcastChannel('loanquality-session')
    channel.postMessage({ type: 'changed' })
    channel.close()
  } catch {
    // Optional cross-tab notifications must not turn a committed login/logout
    // into a reported failure when a browser restricts this feature.
  }
}

export async function getReadiness(): Promise<Readiness> {
  return request<Readiness>('GET', '/health/ready')
}

export async function getVersion(): Promise<ApplicationVersion> {
  return request<ApplicationVersion>('GET', '/api/v1/system/version')
}
