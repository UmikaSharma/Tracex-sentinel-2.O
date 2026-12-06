import { apiClient } from './client'
import type {
  Transaction,
  Alert,
  ScoreRequest,
  ScoreResponse,
  InvestigationNote,
  LoginStep1Response,
  VerifyOTPResponse,
  UserProfile,
  SecurityAuditLog,
} from '@/types'

export const api = {
  health: {
    check: () => apiClient.get<{ status: string; application: string; version: string }>('/health'),
    database: () => apiClient.get<{ status: string; database: string }>('/health/database'),
  },
  auth: {
    loginStep1: (email: string, password: string, remember_me: boolean = false) =>
      apiClient.post<LoginStep1Response>('/auth/login', { email, password, remember_me }),
    verifyOTP: (challenge_token: string, otp: string, remember_me: boolean = false) =>
      apiClient.post<VerifyOTPResponse>('/auth/verify-otp', { challenge_token, otp, remember_me }),
    resendOTP: (challenge_token: string) =>
      apiClient.post<{ status: string; challenge_token: string; masked_email: string; message: string }>(
        '/auth/resend-otp',
        { challenge_token }
      ),
    logout: () => apiClient.post<{ message: string }>('/auth/logout'),
    me: () => apiClient.get<UserProfile>('/auth/me'),
    auditLogs: (skip = 0, limit = 50) =>
      apiClient.get<SecurityAuditLog[]>('/auth/audit-logs', { params: { skip, limit } }),
  },
  transactions: {
    list: (skip = 0, limit = 50) =>
      apiClient.get<Transaction[]>('/transactions', { params: { skip, limit } }),
    get: (id: string) => apiClient.get<Transaction>(`/transactions/${id}`),
    score: (payload: ScoreRequest) =>
      apiClient.post<ScoreResponse>('/transactions/score', payload),
  },
  alerts: {
    list: (skip = 0, limit = 50, review_status?: string) =>
      apiClient.get<Alert[]>('/transactions/alerts', {
        params: { skip, limit, ...(review_status && review_status !== 'ALL' ? { review_status } : {}) },
      }),
    get: (id: string) => apiClient.get<Alert>(`/transactions/alerts/${id}`),
    updateStatus: (id: string, review_status: string) =>
      apiClient.patch<Alert>(`/transactions/alerts/${id}/status`, { review_status }),
    getNotes: (alertId: string) =>
      apiClient.get<InvestigationNote[]>(`/transactions/alerts/${alertId}/notes`),
    createNote: (alertId: string, content: string, author?: string) =>
      apiClient.post<InvestigationNote>(`/transactions/alerts/${alertId}/notes`, { content, author }),
  },
}
