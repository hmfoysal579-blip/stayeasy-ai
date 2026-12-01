// Phase 8.1 — Reception API client
import { authenticatedRequest } from './api'

export const getDashboard = async (token) => {
  return authenticatedRequest('/api/reception/dashboard', token)
}

export const searchReservations = async (token, params = {}) => {
  const qs = new URLSearchParams()
  if (params.q) qs.set('q', params.q)
  if (params.reservation_id != null) qs.set('reservation_id', params.reservation_id)
  if (params.status) qs.set('status', params.status)
  if (params.arrival_date) qs.set('arrival_date', params.arrival_date)
  if (params.limit != null) qs.set('limit', params.limit)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return authenticatedRequest(`/api/reception/reservations${suffix}`, token)
}

export const getReservationDetail = async (token, id) => {
  return authenticatedRequest(`/api/reception/reservations/${id}`, token)
}

export const getAvailableRooms = async (token) => {
  return authenticatedRequest('/api/reception/rooms/available', token)
}

export const checkIn = async (token, reservationId) => {
  return authenticatedRequest('/api/reception/check-in', token, {
    method: 'POST',
    body: JSON.stringify({ reservation_id: reservationId }),
  })
}

export const checkOut = async (token, reservationId) => {
  return authenticatedRequest('/api/reception/check-out', token, {
    method: 'POST',
    body: JSON.stringify({ reservation_id: reservationId }),
  })
}

export const assignRoom = async (token, reservationId, roomId) => {
  return authenticatedRequest('/api/reception/assign-room', token, {
    method: 'POST',
    body: JSON.stringify({ reservation_id: reservationId, room_id: roomId }),
  })
}

export const getHistory = async (token, limit = 50) => {
  return authenticatedRequest(`/api/reception/history?limit=${limit}`, token)
}
