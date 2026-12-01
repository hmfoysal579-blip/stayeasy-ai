// Phase 7.4 — Confirmation API client (uses existing authenticatedRequest)
import { authenticatedRequest } from './api'

export const listConfirmations = async (token, limit = 50) => {
  return authenticatedRequest(`/api/confirmations?limit=${limit}`, token)
}

export const getConfirmation = async (token, id) => {
  return authenticatedRequest(`/api/confirmations/${id}`, token)
}

export const approveConfirmation = async (token, id) => {
  return authenticatedRequest(`/api/confirmations/${id}/approve`, token, {
    method: 'POST',
  })
}

export const rejectConfirmation = async (token, id) => {
  return authenticatedRequest(`/api/confirmations/${id}/reject`, token, {
    method: 'POST',
  })
}
