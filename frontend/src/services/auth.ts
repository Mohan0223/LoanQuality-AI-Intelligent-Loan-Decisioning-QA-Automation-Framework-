import { announceSessionChange, request } from './api'

export interface Principal {
  user_id: string
  email: string
  full_name: string
  roles: string[]
  permissions: string[]
}

export interface UserAccount {
  id: string
  email: string
  full_name: string
  is_active: boolean
  email_verified: boolean
  roles: string[]
  created_at: string
  updated_at: string
}

export interface RegisterInput {
  email: string
  full_name: string
  password: string
  confirm_password: string
  accepted_privacy_terms: boolean
}

export interface SessionResponse {
  user: Principal
  csrf_token: string
}

export interface UserPage {
  items: UserAccount[]
  total: number
  page: number
  page_size: number
}

export interface MessageResponse { message: string }

export function getMe(): Promise<Principal> {
  return request<Principal>('GET', '/api/v1/auth/me', undefined, { authenticated: true })
}

export async function login(email: string, password: string): Promise<SessionResponse> {
  const result = await request<SessionResponse>('POST', '/api/v1/auth/login', { email, password })
  announceSessionChange()
  return result
}

export function register(input: RegisterInput): Promise<{ user: UserAccount }> {
  return request<{ user: UserAccount }>('POST', '/api/v1/auth/register', input)
}

export function verifyEmail(token: string): Promise<MessageResponse> {
  return request<MessageResponse>('POST', '/api/v1/auth/verify-email', { token })
}

export function resendVerification(email: string): Promise<MessageResponse> {
  return request<MessageResponse>('POST', '/api/v1/auth/resend-verification', { email })
}

export function forgotPassword(email: string): Promise<MessageResponse> {
  return request<MessageResponse>('POST', '/api/v1/auth/forgot-password', { email })
}

export async function resetPassword(token: string, newPassword: string, confirmation: string): Promise<void> {
  await request<void>('POST', '/api/v1/auth/reset-password', {
    token, new_password: newPassword, new_password_confirmation: confirmation,
  })
  announceSessionChange()
}

export async function changePassword(current: string, newPassword: string, confirmation: string): Promise<void> {
  await request<void>('PATCH', '/api/v1/auth/password', {
    current_password: current, new_password: newPassword, new_password_confirmation: confirmation,
  }, { authenticated: true })
  announceSessionChange()
}

export async function logout(): Promise<void> {
  // The API can revoke a valid refresh family even when its access cookie has expired.
  await request<void>('POST', '/api/v1/auth/logout', {})
  announceSessionChange()
}

export function updateProfile(userId: string, fullName: string): Promise<UserAccount> {
  return request<UserAccount>('PATCH', `/api/v1/users/${encodeURIComponent(userId)}`, { full_name: fullName }, { authenticated: true })
}

export function getUser(userId: string): Promise<UserAccount> {
  return request<UserAccount>('GET', `/api/v1/users/${encodeURIComponent(userId)}`, undefined, { authenticated: true })
}

export function listUsers(page = 1, pageSize = 20): Promise<UserPage> {
  return request<UserPage>('GET', `/api/v1/users?page=${page}&page_size=${pageSize}`, undefined, { authenticated: true })
}

export function updateUserStatus(userId: string, isActive: boolean): Promise<UserAccount> {
  return request<UserAccount>('PATCH', `/api/v1/users/${encodeURIComponent(userId)}/status`, { is_active: isActive }, { authenticated: true })
}

export function updateUserRoles(userId: string, roles: string[]): Promise<UserAccount> {
  return request<UserAccount>('PUT', `/api/v1/users/${encodeURIComponent(userId)}/roles`, { roles }, { authenticated: true })
}
