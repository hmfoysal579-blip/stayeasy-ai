import { useState } from 'react'
import { loginUser } from '../../services/api'

function Login(props) {
  const { onLoginSuccess } = props
  
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})

  const validateForm = () => {
    const errors = {}

    if (!username.trim()) {
      errors.username = 'Username is required'
    }

    if (!password.trim()) {
      errors.password = 'Password is required'
    }

    setFieldErrors(errors)
    return Object.keys(errors).length === 0
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')

    // Validate form
    if (!validateForm()) {
      return
    }

    setLoading(true)

    try {
      const response = await loginUser(username, password)
      
      console.log('✓ Login response:', response)
      
      // Successful login - response now includes access_token
      if (response && response.access_token && response.user) {
        console.log('✓ Access token received')
        console.log('✓ Calling onLoginSuccess with user and token')
        
        // Verify onLoginSuccess is a function
        if (typeof onLoginSuccess === 'function') {
          // Pass both user and token to the login handler
          onLoginSuccess({
            user: response.user,
            accessToken: response.access_token,
            tokenType: response.token_type
          })
        } else {
          console.error('✗ onLoginSuccess is not a function:', onLoginSuccess)
          setError('An error occurred. Please refresh the page and try again.')
        }
      } else {
        console.error('✗ No token/user data in response:', response)
        setError('Unexpected response from server. Please try again.')
      }
    } catch (err) {
      console.error('✗ Login error:', err)
      
      // Handle different error types
      if (err.status === 401) {
        setError('Invalid username or password')
      } else if (err.status === 403) {
        setError('User account is inactive')
      } else if (err.message === 'Network Error') {
        setError('Unable to connect to the server. Please try again.')
      } else {
        setError(err.message || 'An error occurred. Please try again.')
      }
      
      // Clear password for security
      setPassword('')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-container">
      <div className="login-header">
        <h1>StayEasy.ai</h1>
        <p>Hotel Management System</p>
      </div>

      {error && (
        <div className="form-error show">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="login-form" noValidate>
        <div className="form-group">
          <label htmlFor="username">Username</label>
          <input
            id="username"
            type="text"
            value={username}
            onChange={(e) => {
              setUsername(e.target.value)
              if (fieldErrors.username) {
                setFieldErrors({ ...fieldErrors, username: '' })
              }
            }}
            placeholder="Enter your username"
            disabled={loading}
            autoComplete="username"
            autoFocus
          />
          {fieldErrors.username && (
            <span className="error-message show">
              {fieldErrors.username}
            </span>
          )}
        </div>

        <div className="form-group">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value)
              if (fieldErrors.password) {
                setFieldErrors({ ...fieldErrors, password: '' })
              }
            }}
            placeholder="Enter your password"
            disabled={loading}
            autoComplete="current-password"
          />
          {fieldErrors.password && (
            <span className="error-message show">
              {fieldErrors.password}
            </span>
          )}
        </div>

        <button
          type="submit"
          className="login-button"
          disabled={loading}
        >
          <span className="button-content">
            {loading && <span className="loading-spinner"></span>}
            {loading ? 'Logging in...' : 'Login'}
          </span>
        </button>
      </form>

      <p style={{ textAlign: 'center', marginTop: '20px', color: '#666', fontSize: '12px' }}>
        Test User: testuser / TestPassword123!
      </p>
    </div>
  )
}

export default Login