import { authenticatedRequest } from './api'

export const getDashboard = async (token) => authenticatedRequest('/api/maintenance/dashboard', token)
export const listTasks = async (token, params = {}) => {
  const qs = new URLSearchParams()
  if (params.status) qs.set('status', params.status)
  return authenticatedRequest(`/api/maintenance?${qs.toString()}`, token)
}
export const getTask = async (token, id) => authenticatedRequest(`/api/maintenance/${id}`, token)
export const createTask = async (token, payload) => authenticatedRequest('/api/maintenance', token, { method: 'POST', body: JSON.stringify(payload) })
export const updateTask = async (token, id, payload) => authenticatedRequest(`/api/maintenance/${id}`, token, { method: 'PUT', body: JSON.stringify(payload) })
export const getTaskHistory = async (token, id) => authenticatedRequest(`/api/maintenance/${id}/history`, token)
