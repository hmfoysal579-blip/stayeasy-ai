import { useState, lazy, Suspense } from 'react'
import Login from './pages/Login/Login'
import Dashboard from './pages/Dashboard/Dashboard'
import Confirmations from './pages/Confirmations/Confirmations'
import Audit from './pages/Audit/Audit'
import Reception from './pages/Reception/Reception'
import Housekeeping from './pages/Housekeeping/Housekeeping'
import Maintenance from './pages/Maintenance/Maintenance'
import Restaurant from './pages/Restaurant/Restaurant'
import GuestExperience from './pages/GuestExperience/GuestExperience'
import Chat from './pages/Chat/Chat'
const Analytics = lazy(() => import('./pages/Analytics/Analytics'))
import GuestPortal from './pages/GuestPortal/GuestPortal'
import Sidebar from './components/Sidebar'
import { LoadingSpinner } from './components/ui'
import { clearStoredToken } from './services/api'
import { hasPermission, PAGE_PERMISSIONS } from './utils/permissions'
import './App.css'

function App() {
  const [currentPage, setCurrentPage] = useState('login')
  const [currentUser, setCurrentUser] = useState(null)
  const [accessToken, setAccessToken] = useState(null)

  const handleLoginSuccess = (loginData) => {
    const { user, accessToken, access_token } = loginData; 
    const token = accessToken || access_token
    setCurrentUser(user)
    setAccessToken(token)
    setCurrentPage('dashboard')
  }

  const handleLogout = () => {
    clearStoredToken()
    setCurrentUser(null)
    setAccessToken(null)
    setCurrentPage('login')
  }

  // Direct Guest Portal route (bypasses login and sidebar)
  const urlParams = new URLSearchParams(window.location.search);
  if (urlParams.get('page') === 'guest') {
    return <GuestPortal accessToken={accessToken} />;
  }

  // If the logged-in user is a Guest, show ONLY the Guest Portal (Image 3)
  if (currentUser?.role === 'guest') {
    return <GuestPortal accessToken={accessToken} />;
  }

  if (currentPage === 'login') {
    return <div className="app"><Login onLoginSuccess={handleLoginSuccess} /></div>
  }

  // Route Protection
  const requiredPermission = PAGE_PERMISSIONS[currentPage];
  const role = currentUser?.role || 'guest';
  const canAccess = !requiredPermission || hasPermission(role, requiredPermission);

  const renderPage = () => {
    if (!canAccess) {
      return (
        <div className="flex flex-col items-center justify-center h-[70vh] text-center px-4">
          <div className="text-6xl mb-4">🚫</div>
          <h2 className="text-2xl font-bold text-slate-800 mb-2">Access Denied</h2>
          <p className="text-slate-500 mb-6 max-w-md">Your role ({role}) does not have permission to view this page. If you believe this is an error, please contact your administrator.</p>
          <button onClick={() => setCurrentPage('dashboard')} className="bg-[#0284c7] text-white px-6 py-2 rounded-lg font-medium hover:bg-[#0369a1] transition-colors">Return to Dashboard</button>
        </div>
      );
    }

    switch (currentPage) {
      case 'dashboard': return <Dashboard user={currentUser} accessToken={accessToken} onLogout={handleLogout} />;
      case 'confirmations': return <Confirmations user={currentUser} accessToken={accessToken} onNavigate={setCurrentPage} />;
      case 'audit': return <Audit user={currentUser} accessToken={accessToken} onNavigate={setCurrentPage} />;
      case 'reception': return <Reception user={currentUser} accessToken={accessToken} onNavigate={setCurrentPage} />;
      case 'housekeeping': return <Housekeeping user={currentUser} accessToken={accessToken} onNavigate={setCurrentPage} />;
      case 'maintenance': return <Maintenance user={currentUser} accessToken={accessToken} />;
      case 'restaurant': return <Restaurant user={currentUser} accessToken={accessToken} />;
      case 'guest_experience': return <GuestExperience accessToken={accessToken} user={currentUser} />;
      case 'chat': return <Chat user={currentUser} accessToken={accessToken} />;
      case 'analytics': return (
        <Suspense fallback={<LoadingSpinner fullPage text="Loading analytics..." />}>
          <Analytics accessToken={accessToken} />
        </Suspense>
      );
      default: return <Dashboard user={currentUser} accessToken={accessToken} onLogout={handleLogout} />;
    }
  };

  return (
    <div className="flex bg-slate-50 min-h-screen">
      <Sidebar 
        currentPage={currentPage} 
        setCurrentPage={setCurrentPage} 
        user={currentUser} 
        onLogout={handleLogout} 
        accessToken={accessToken}
      />
      
      <div className="ml-64 flex-1 p-8 w-full">
        {renderPage()}
      </div>
    </div>
  )
}

export default App
