import { authenticatedRequest } from './api'

export const listNotifications = async (token, isRead = null, limit = 20) => {
  let url = `/api/notifications?limit=${limit}`
  if (isRead !== null) url += `&is_read=${isRead}`
  return authenticatedRequest(url, token)
}

export const getUnreadCount = async (token) => {
  return authenticatedRequest('/api/notifications/unread-count', token)
}

export const markNotificationRead = async (token, id) => {
  return authenticatedRequest(`/api/notifications/${id}/read`, token, {
    method: 'PUT',
  })
}

export const markAllNotificationsRead = async (token) => {
  return authenticatedRequest('/api/notifications/read-all', token, {
    method: 'PUT',
  })
}
