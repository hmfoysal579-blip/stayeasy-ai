import { authenticatedRequest } from './api'

export const getStats = async (token) => authenticatedRequest('/api/guest-experience/dashboard', token)

export const listComplaints = async (token, status = '') => {
  const qs = status ? `?status=${status}` : ''
  return authenticatedRequest(`/api/guest-experience/complaints${qs}`, token)
}

export const createComplaint = async (token, payload) => {
  return authenticatedRequest('/api/guest-experience/complaints', token, {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export const updateComplaint = async (token, id, payload) => {
  return authenticatedRequest(`/api/guest-experience/complaints/${id}`, token, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export const listFeedback = async (token) => {
  return authenticatedRequest('/api/guest-experience/feedback', token)
}
