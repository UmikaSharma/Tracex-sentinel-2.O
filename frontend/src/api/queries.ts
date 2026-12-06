import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from './endpoints'
import type { ScoreRequest } from '@/types'

export const QUERY_KEYS = {
  health: ['health'],
  currentUser: ['currentUser'],
  auditLogs: (skip: number, limit: number) => ['auditLogs', skip, limit],
  transactions: (skip: number, limit: number) => ['transactions', skip, limit],
  transaction: (id: string) => ['transaction', id],
  alerts: (skip: number, limit: number, status?: string) => ['alerts', skip, limit, status],
  alert: (id: string) => ['alert', id],
  investigationNotes: (alertId: string) => ['investigationNotes', alertId],
}

export function useCurrentUser() {
  const token =
    typeof window !== 'undefined'
      ? localStorage.getItem('tracex_session_token') || sessionStorage.getItem('tracex_session_token')
      : null

  return useQuery({
    queryKey: QUERY_KEYS.currentUser,
    queryFn: () => api.auth.me().then(r => r.data),
    enabled: !!token,
    retry: false,
    staleTime: 60_000,
  })
}

export function useSecurityAuditLogs(skip = 0, limit = 50) {
  return useQuery({
    queryKey: QUERY_KEYS.auditLogs(skip, limit),
    queryFn: () => api.auth.auditLogs(skip, limit).then(r => r.data),
    staleTime: 10_000,
  })
}

export function useHealth() {
  return useQuery({
    queryKey: QUERY_KEYS.health,
    queryFn: async () => {
      const [apiRes, dbRes] = await Promise.allSettled([
        api.health.check(),
        api.health.database(),
      ])
      return {
        online: apiRes.status === 'fulfilled',
        apiStatus: apiRes.status === 'fulfilled' ? apiRes.value.data.status : 'offline',
        dbStatus: dbRes.status === 'fulfilled' ? dbRes.value.data.status : 'disconnected',
        version: apiRes.status === 'fulfilled' ? apiRes.value.data.version : 'unknown',
        error: apiRes.status === 'rejected' ? (apiRes.reason as Error).message : undefined,
      }
    },
    refetchInterval: 30_000,
    retry: 1,
  })
}

export function useTransactions(skip = 0, limit = 50) {
  return useQuery({
    queryKey: QUERY_KEYS.transactions(skip, limit),
    queryFn: () => api.transactions.list(skip, limit).then(r => r.data),
    staleTime: 15_000,
  })
}

export function useTransaction(id: string) {
  return useQuery({
    queryKey: QUERY_KEYS.transaction(id),
    queryFn: () => api.transactions.get(id).then(r => r.data),
    enabled: !!id,
  })
}

export function useAlerts(skip = 0, limit = 50, status?: string) {
  return useQuery({
    queryKey: QUERY_KEYS.alerts(skip, limit, status),
    queryFn: () => api.alerts.list(skip, limit, status).then(r => r.data),
    staleTime: 15_000,
  })
}

export function useAlert(id: string) {
  return useQuery({
    queryKey: QUERY_KEYS.alert(id),
    queryFn: () => api.alerts.get(id).then(r => r.data),
    enabled: !!id,
  })
}

export function useInvestigationNotes(alertId: string) {
  return useQuery({
    queryKey: QUERY_KEYS.investigationNotes(alertId),
    queryFn: () => api.alerts.getNotes(alertId).then(r => r.data),
    enabled: !!alertId,
    staleTime: 5_000,
  })
}

export function useCreateInvestigationNote() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ alertId, content, author }: { alertId: string; content: string; author?: string }) =>
      api.alerts.createNote(alertId, content, author).then(r => r.data),
    onSuccess: (_, variables) => {
      qc.invalidateQueries({ queryKey: QUERY_KEYS.investigationNotes(variables.alertId) })
    },
  })
}

export function useScoreTransaction() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: ScoreRequest) => api.transactions.score(payload).then(r => r.data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['alerts'] }) },
  })
}

export function useUpdateAlertStatus() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      api.alerts.updateStatus(id, status).then(r => r.data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['alerts'] }) },
  })
}
