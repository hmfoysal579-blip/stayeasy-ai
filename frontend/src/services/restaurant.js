import { authenticatedRequest } from './api'

export const listOrders = async (token, status = '') => {
  const qs = status ? `?status_filter=${status}` : ''
  return authenticatedRequest(`/api/restaurant/orders${qs}`, token)
}

export const updateOrderStatus = async (token, id, status) => {
  return authenticatedRequest(`/api/restaurant/orders/${id}/status`, token, {
    method: 'PUT',
    body: JSON.stringify({ status })
  })
}

export const createOrder = async (token, payload) => {
  return authenticatedRequest('/api/restaurant/orders', token, {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export const getMenuItems = async (token) => {
  return authenticatedRequest('/api/restaurant/menu-items', token)
}
