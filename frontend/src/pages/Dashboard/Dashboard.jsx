import './Dashboard.css'

function Dashboard({ user, accessToken, onLogout }) {
  return (
    <div className="dashboard-container">
      <div className="dashboard-header">
        <h1>StayEasy.ai</h1>
        <h2>Dashboard</h2>
      </div>

      <div className="dashboard-content">
        <div className="welcome-section">
          <h3>Welcome, {user?.full_name || user?.username}!</h3>
          
          <div className="user-details">
            <div className="detail-card">
              <span className="detail-label">Username:</span>
              <span className="detail-value">{user?.username}</span>
            </div>
            
            <div className="detail-card">
              <span className="detail-label">Email:</span>
              <span className="detail-value">{user?.email}</span>
            </div>
            
            <div className="detail-card">
              <span className="detail-label">Role:</span>
              <span className="detail-value">{user?.role}</span>
            </div>
            
            <div className="detail-card">
              <span className="detail-label">User ID:</span>
              <span className="detail-value">{user?.id}</span>
            </div>
          </div>

          {accessToken && (
            <div className="auth-status" style={{ marginTop: '20px', padding: '10px', backgroundColor: '#d4edda', borderRadius: '4px', color: '#155724', fontSize: '12px' }}>
              ✓ Authenticated with access token
            </div>
          )}
        </div>

        <div className="dashboard-navigation">
          <h3>Navigation</h3>
          <div className="nav-links">
            <div className="nav-placeholder">
              <span>🏠 Dashboard</span>
              <span className="badge">Active</span>
            </div>
            <div className="nav-placeholder">
              <span>👤 Profile (Coming Soon)</span>
            </div>
          </div>
        </div>

        <div className="dashboard-footer">
          <p>This is the dashboard foundation. Full hotel management features will be added in future phases.</p>
        </div>
      </div>

      <div className="dashboard-actions">
        <button onClick={onLogout} className="logout-btn">
          Logout
        </button>
      </div>
    </div>
  )
}

export default Dashboard