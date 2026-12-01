import { authenticatedRequest } from './api'

export const createRequest = async (token, payload) => {
  return authenticatedRequest('/api/guest-requests', token, {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export const listRequests = async (token, params = {}) => {
  const qs = new URLSearchParams()
  if (params.department) qs.set('department', params.department)
  if (params.status) qs.set('status', params.status)
  return authenticatedRequest(`/api/guest-requests?${qs.toString()}`, token)
}

export const replyToRequest = async (token, id, payload) => {
  return authenticatedRequest(`/api/guest-requests/${id}/reply`, token, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}
