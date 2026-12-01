import React from 'react';
import NotificationBell from './NotificationBell';
import { hasPermission } from '../utils/permissions';

export default function Sidebar({ currentPage, setCurrentPage, user, onLogout, accessToken }) {
  const role = user?.role || 'guest';

  // Define navigation items with their required permissions
  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: '📊', permission: null },
    { id: 'analytics', label: 'Analytics', icon: '📈', permission: 'report.view' },
    { id: 'reception', label: 'Reception', icon: '🛎️', permission: 'reservation.view' },
    { id: 'housekeeping', label: 'Housekeeping', icon: '🧹', permission: 'housekeeping.view' },
    { id: 'maintenance', label: 'Maintenance', icon: '🔧', permission: 'maintenance.view' },
    { id: 'restaurant', label: 'Room Service', icon: '🍽️', permission: 'restaurant.view' },
    { id: 'guest_experience', label: 'Guest Experience', icon: '🌟', permission: 'complaint.view' },
    { id: 'audit', label: 'Audit Logs', icon: '📋', permission: 'report.view' },
    { id: 'confirmations', label: 'Confirmations', icon: '✅', permission: 'report.view' },
    { id: 'chat', label: 'AI Chat', icon: '🤖', permission: null },
  ];

  // Filter items based on actual permissions
  const visibleNavItems = navItems.filter(item => {
    if (!item.permission) return true;
    return hasPermission(role, item.permission);
  });

  return (
    <div className="w-64 bg-sidebar text-slate-300 flex flex-col h-screen fixed top-0 left-0 z-50 overflow-y-auto">
      <div className="p-6 flex items-center gap-3 border-b border-slate-800 shrink-0">
        <div className="text-2xl">🏨</div>
        <h1 className="text-xl font-bold text-white tracking-wide flex-1">StayEasy.ai</h1>
        <NotificationBell accessToken={accessToken} />
      </div>

      <nav className="flex-1 py-4">
        <ul className="space-y-1">
          {visibleNavItems.map((item) => (
            <li key={item.id}>
              <button
                onClick={() => setCurrentPage(item.id)}
                className={`w-full flex items-center gap-3 px-6 py-3 text-sm font-medium transition-colors
                  ${currentPage === item.id 
                    ? 'bg-brand text-white border-r-4 border-white' 
                    : 'hover:bg-slate-800 hover:text-white'}`}
              >
                <span>{item.icon}</span>
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      </nav>

      <div className="p-4 border-t border-slate-800 shrink-0">
        <div className="mb-3 px-2">
          <p className="text-xs text-slate-500 uppercase tracking-wider">Logged in as</p>
          <p className="text-sm font-medium text-white truncate capitalize">{user?.username} ({role})</p>
        </div>
        <button 
          onClick={onLogout}
          className="w-full text-left px-2 py-2 text-sm text-red-400 hover:text-red-300 hover:bg-slate-800 rounded transition-colors"
        >
          Logout
        </button>
      </div>
    </div>
  );
}
