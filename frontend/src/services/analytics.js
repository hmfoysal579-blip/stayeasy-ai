import { authenticatedRequest } from './api'

export const getDashboard = async (token) => {
  return authenticatedRequest('/api/management/dashboard', token)
}

export const getTrends = async (token, startDate, endDate) => {
  return authenticatedRequest(`/api/analytics/trends?start_date=${startDate}&end_date=${endDate}`, token)
}
