// Configure the backend base URL
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''

// Token persistence key
const TOKEN_KEY = 'stayeasy_token'
let sessionExpiredInFlight = false

/**
 * Read the auth token from localStorage.
 */
export const getStoredToken = () => {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

/**
 * Persist the auth token to localStorage. Passing null/undefined clears it.
 */
export const setStoredToken = (token) => {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token)
    } else {
      localStorage.removeItem(TOKEN_KEY)
    }
  } catch {
    // localStorage may be unavailable (e.g. private mode); fail silently
  }
}

/**
 * Clear the auth token from localStorage.
 */
export const clearStoredToken = () => {
  try {
    localStorage.removeItem(TOKEN_KEY)
  } catch {
    // Ignore
  }
}

/**
 * Maps technical error responses to human-readable messages.
 */
const formatErrorMessage = (status, data) => {
  if (status === 422 && data?.detail && Array.isArray(data.detail)) {
    return data.detail.map(err => `${err.loc.join('.')}: ${err.msg}`).join(', ')
  }
  if (data?.detail && typeof data.detail === 'string') {
    return data.detail
  }
  switch (status) {
    case 400: return 'Invalid request. Please check your input.'
    case 401: return 'Your session has expired. Please log in again.'
    case 403: return 'You do not have permission to perform this action.'
    case 404: return 'The requested resource was not found.'
    case 409: return 'This action conflicts with existing data.'
    case 429: return 'Too many requests. Please try again later.'
    case 500: return 'A server error occurred. Our team has been notified.'
    case 502:
    case 503:
    case 504: return 'The service is temporarily unavailable. Please try again.'
    default: return 'An unexpected error occurred. Please try again.'
  }
}

/**
 * Handle a 401 Unauthorized response.
 * - Clears the stored auth token
 * - Shows the exact session-expired message
 * - Redirects to the login page
 */
const handleSessionExpired = () => {
  if (sessionExpiredInFlight) return
  sessionExpiredInFlight = true
  clearStoredToken()
  try {
    alert('Your session has expired. Please log in again.')
  } catch {
    // alert may be blocked; still redirect
  }
  // Force a fresh mount at the root — App.jsx will show the login page
  window.location.href = '/'
}

/**
 * Generic API request handler.
 */
const apiRequest = async (endpoint, options = {}) => {
  const url = `${API_BASE_URL}${endpoint}`

  try {
    const response = await fetch(url, {
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
      ...options,
    })

    // Parse response body safely
    let data = {}
    const contentType = response.headers.get('content-type') || ''
    if (contentType.includes('application/json')) {
      data = await response.json().catch(() => ({}))
    } else {
      data = await response.text().catch(() => '')
    }

    // On 401 (except login failures), trigger session-expired flow
    if (response.status === 401 && !endpoint.includes('/auth/login')) {
      handleSessionExpired()
      const error = new Error('Your session has expired. Please log in again.')
      error.status = 401
      error.data = data
      throw error
    }

    if (!response.ok) {
      const error = new Error(formatErrorMessage(response.status, data))
      error.status = response.status
      error.data = data
      throw error
    }

    return data
  } catch (err) {
    if (err instanceof TypeError && err.message.toLowerCase().includes('fetch')) {
      const networkError = new Error('Network error. Please check your internet connection.')
      networkError.status = 0
      throw networkError
    }
    throw err
  }
}

/**
 * Login user with username and password.
 * Automatically persists the token to localStorage on success.
 */
export const loginUser = async (username, password) => {
  const data = await apiRequest('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })
  const token = data?.access_token || data?.accessToken
  if (token) {
    setStoredToken(token)
  }
  return data
}

/**
 * Make an authenticated API request.
 * Always reads the token from localStorage (falls back to the passed
 * token if localStorage is empty for any reason).
 */
export const authenticatedRequest = async (endpoint, token, options = {}) => {
  // Always read from localStorage — never trust the in-memory token.
  // If localStorage is empty (cleared, or session revoked externally),
  // this means the session is no longer valid.
  const activeToken = getStoredToken()
  if (!activeToken) {
    handleSessionExpired()
    const err = new Error('Your session has expired. Please log in again.')
    err.status = 401
    throw err
  }
  return apiRequest(endpoint, {
    ...options,
    headers: {
      Authorization: `Bearer ${activeToken}`,
      ...options.headers,
    },
  })
}

export default {
  loginUser,
  authenticatedRequest,
  getStoredToken,
  setStoredToken,
  clearStoredToken,
}
