import { authenticatedRequest } from './api'

export const getAuditStats = async (token) => {
  return authenticatedRequest('/api/audit/stats', token)
}

export const listAuditLogs = async (token, params = {}) => {
  const qs = new URLSearchParams()
  if (params.limit != null) qs.set('limit', params.limit)
  if (params.offset != null) qs.set('offset', params.offset)
  if (params.event_type) qs.set('event_type', params.event_type)
  if (params.actor_user_id != null) qs.set('actor_user_id', params.actor_user_id)
  if (params.resource_type) qs.set('resource_type', params.resource_type)
  if (params.resource_ref) qs.set('resource_ref', params.resource_ref)
  if (params.outcome) qs.set('outcome', params.outcome)
  if (params.action) qs.set('action', params.action)
  if (params.q) qs.set('q', params.q)
  if (params.since) qs.set('since', params.since)
  if (params.until) qs.set('until', params.until)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return authenticatedRequest(`/api/audit${suffix}`, token)
}

export const getAuditLog = async (token, id) => {
  return authenticatedRequest(`/api/audit/${id}`, token)
}
