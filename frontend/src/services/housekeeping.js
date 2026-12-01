// Phase 8.2 â€” Housekeeping API client
import { authenticatedRequest } from './api'

export const getDashboard = async (token) => {
  return authenticatedRequest('/api/housekeeping/dashboard', token)
}

export const listTasks = async (token, params = {}) => {
  const qs = new URLSearchParams()
  if (params.status) qs.set('status', params.status)
  if (params.room_id != null) qs.set('room_id', params.room_id)
  if (params.assigned_user_id != null) qs.set('assigned_user_id', params.assigned_user_id)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return authenticatedRequest(`/api/housekeeping${suffix}`, token)
}

export const getTask = async (token, id) => {
  return authenticatedRequest(`/api/housekeeping/${id}`, token)
}

export const createTask = async (token, payload) => {
  return authenticatedRequest('/api/housekeeping', token, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export const updateTask = async (token, id, payload) => {
  return authenticatedRequest(`/api/housekeeping/${id}`, token, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

export const getGeneralHistory = async (token, limit = 50) => {
  return authenticatedRequest(`/api/housekeeping/history?limit=\${limit}`, token)
}

export const getTaskHistory = async (token, id) => {
  return authenticatedRequest(`/api/housekeeping/${id}/history`, token)
}

export const getHistory = async (token, limit = 50) => {
  // Note: only per-task history endpoint exists; general history uses /api/audit
  return authenticatedRequest(`/api/audit?event_type=housekeeping.task_created&limit=${limit}`, token)
}

