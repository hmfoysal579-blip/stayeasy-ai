import { useState, useEffect, useRef } from 'react'
import {
  listNotifications,
  getUnreadCount,
  markNotificationRead,
  markAllNotificationsRead,
} from '../services/notifications'

function fmtTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const now = new Date()
  const diff = Math.floor((now - d) / 1000)
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
  return `${Math.floor(diff / 86400)}d ago`
}

function priorityColor(p) {
  if (p === 'urgent') return 'border-l-red-500'
  if (p === 'high') return 'border-l-amber-500'
  if (p === 'low') return 'border-l-slate-300'
  return 'border-l-blue-400'
}

export default function NotificationBell({ accessToken }) {
  const [notifications, setNotifications] = useState([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const dropdownRef = useRef(null)

  const loadAll = async () => {
    if (!accessToken) return
    try {
      const [notifs, count] = await Promise.all([
        listNotifications(accessToken, null, 20),
        getUnreadCount(accessToken),
      ])
      setNotifications(notifs || [])
      setUnreadCount(count.count || 0)
    } catch (e) {
      console.error('Failed to load notifications:', e.message)
    }
  }

  useEffect(() => {
    loadAll()
    const interval = setInterval(loadAll, 30000) // poll every 30s
    return () => clearInterval(interval)
  }, [accessToken])

  useEffect(() => {
    const handler = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const handleMarkRead = async (id) => {
    setLoading(true)
    try {
      await markNotificationRead(accessToken, id)
      await loadAll()
    } catch (e) {
      console.error(e.message)
    } finally {
      setLoading(false)
    }
  }

  const handleMarkAllRead = async () => {
    setLoading(true)
    try {
      await markAllNotificationsRead(accessToken)
      await loadAll()
    } catch (e) {
      console.error(e.message)
    } finally {
      setLoading(false)
    }
  }

  const toggleOpen = () => {
    setOpen(!open)
    if (!open) loadAll()
  }

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={toggleOpen}
        className="relative w-9 h-9 rounded-full bg-slate-800 hover:bg-slate-700 flex items-center justify-center transition-colors"
        aria-label="Notifications"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
          strokeWidth={2}
          stroke="currentColor"
          className="w-5 h-5 text-slate-300"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M14.857 17.082a23.848 23.848 0 005.454-1.31A8.967 8.967 0 0118 9.75V9A6 6 0 006 9v.75a8.967 8.967 0 01-2.312 6.022c1.733.64 3.56 1.085 5.455 1.31m5.714 0a24.255 24.255 0 01-5.714 0m5.714 0a3 3 0 11-5.714 0"
          />
        </svg>
        {unreadCount > 0 && (
          <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 bg-red-500 text-white text-[10px] font-bold rounded-full flex items-center justify-center">
            {unreadCount > 99 ? '99+' : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 mt-2 w-96 max-w-[calc(100vw-2rem)] bg-white rounded-xl shadow-2xl border border-slate-200 z-[100] overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between bg-slate-50">
            <h3 className="font-semibold text-slate-800 text-sm">Notifications</h3>
            {unreadCount > 0 && (
              <button
                onClick={handleMarkAllRead}
                disabled={loading}
                className="text-xs text-brand hover:underline font-medium disabled:opacity-50"
              >
                Mark all as read
              </button>
            )}
          </div>

          <div className="max-h-96 overflow-y-auto">
            {notifications.length === 0 && (
              <div className="p-8 text-center text-sm text-slate-500">
                No notifications yet.
              </div>
            )}

            {notifications.map((n) => (
              <div
                key={n.id}
                className={`px-4 py-3 border-b border-slate-100 border-l-4 ${priorityColor(n.priority)} ${
                  n.is_read ? 'bg-white' : 'bg-blue-50/30'
                } hover:bg-slate-50 transition-colors`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-[10px] uppercase tracking-wider font-bold text-slate-500">
                        {n.category}
                      </span>
                      {!n.is_read && (
                        <span className="w-2 h-2 rounded-full bg-brand shrink-0"></span>
                      )}
                    </div>
                    <p className={`text-sm ${n.is_read ? 'text-slate-600' : 'text-slate-900 font-semibold'}`}>
                      {n.title}
                    </p>
                    <p className="text-xs text-slate-500 mt-0.5 leading-snug">{n.body}</p>
                    <p className="text-[10px] text-slate-400 mt-1">{fmtTime(n.created_at)}</p>
                  </div>
                  {!n.is_read && (
                    <button
                      onClick={() => handleMarkRead(n.id)}
                      disabled={loading}
                      className="text-[11px] text-brand hover:underline shrink-0 mt-1 disabled:opacity-50"
                    >
                      Mark read
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="px-4 py-2 border-t border-slate-200 bg-slate-50 text-center">
            <button
              onClick={loadAll}
              disabled={loading}
              className="text-xs text-slate-500 hover:text-brand transition-colors disabled:opacity-50"
            >
              {loading ? 'Refreshing...' : 'Refresh'}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
