import { useState, useEffect, useCallback } from 'react'
import {
  getDashboard,
  listTasks,
  getTask,
  updateTask,
  createTask,
  getTaskHistory,
  getGeneralHistory,
} from '../../services/housekeeping'
import './Housekeeping.css'
import { hasPermission } from '../../utils/permissions'
import { LoadingSpinner, ErrorState, EmptyState } from '../../components/ui'

function fmtTime(iso) {
  if (!iso) return '—'
  try { return new Date(iso).toLocaleString() } catch { return iso }
}

const STATUS_OPTIONS = ['pending', 'in_progress', 'completed']
const PRIORITY_OPTIONS = ['low', 'normal', 'high', 'urgent']

function Housekeeping({ user, accessToken, onNavigate }) {
  const canUpdate = hasPermission(user?.role, 'housekeeping.update');
  const [tab, setTab] = useState('dashboard')
  const [dashboard, setDashboard] = useState(null)
  const [tasks, setTasks] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [success, setSuccess] = useState(null)

  const [statusFilter, setStatusFilter] = useState('')
  const [priorityFilter, setPriorityFilter] = useState('')
  const [selectedTask, setSelectedTask] = useState(null)
  const [taskHistory, setTaskHistory] = useState([])
  const [generalHistory, setGeneralHistory] = useState([])
  const [guestRequests, setGuestRequests] = useState([])
  const [replyText, setReplyText] = useState({})
  const [actionLoading, setActionLoading] = useState(false)

  // Create form state
  const [showCreate, setShowCreate] = useState(false)
  const [newRoomId, setNewRoomId] = useState('')
  const [newPriority, setNewPriority] = useState('normal')
  const [newNotes, setNewNotes] = useState('')

  const clearBanners = () => { setError(null); setSuccess(null) }

  const loadDashboard = useCallback(async () => {
    clearBanners(); setLoading(true)
    try {
      const data = await getDashboard(accessToken)
      setDashboard(data)
    } catch (e) {
      setError(e.message || 'Failed to load dashboard')
    } finally {
      setLoading(false)
    }
  }, [accessToken])

  const loadGeneralHistory = useCallback(async () => {
    clearBanners(); setLoading(true)
    try {
      const data = await getGeneralHistory(accessToken)
      setGeneralHistory(data.items || [])
    } catch (e) {
      setError(e.message || 'Failed to load history')
    } finally {
      setLoading(false)
    }
  }, [accessToken])

  const loadGuestRequests = useCallback(async () => {
    setLoading(true)
    try { setGuestRequests(await listRequests(accessToken) || []) } catch (e) { setError(e.message) } finally { setLoading(false) }
  }, [accessToken])

  const loadTasks = useCallback(async () => {
    setLoading(true)
    try {
      const params = {}
      if (statusFilter) params.status = statusFilter
      const rows = await listTasks(accessToken, params)
      setTasks(rows || [])
    } catch (e) {
      setError(e.message || 'Failed to load tasks')
    } finally {
      setLoading(false)
    }
  }, [accessToken, statusFilter])

  useEffect(() => {
    if (tab === 'dashboard') loadDashboard()
    else if (tab === 'tasks') loadTasks()
    else if (tab === 'history') loadGeneralHistory()
    else if (tab === 'guest') loadGuestRequests()
  }, [tab, loadDashboard, loadTasks, loadGeneralHistory])

  const openTask = async (id) => {
    clearBanners(); setLoading(true)
    try {
      const [detail, hist] = await Promise.all([
        getTask(accessToken, id),
        getTaskHistory(accessToken, id),
      ])
      setSelectedTask(detail)
      setTaskHistory(hist.items || [])
    } catch (e) {
      setError(e.message || 'Failed to load task')
    } finally {
      setLoading(false)
    }
  }

  const updateStatus = async (newStatus) => {
    if (!selectedTask || actionLoading) return
    setActionLoading(true); clearBanners()
    try {
      await updateTask(accessToken, selectedTask.id, { status: newStatus })
      setSuccess(`Task status updated to ${newStatus}`)
      await openTask(selectedTask.id)
      await loadTasks()
    } catch (e) {
      setError(e.message || 'Update failed')
    } finally {
      setActionLoading(false)
    }
  }

  const updatePriority = async (newPriority) => {
    if (!selectedTask || actionLoading) return
    setActionLoading(true); clearBanners()
    try {
      await updateTask(accessToken, selectedTask.id, { priority: newPriority })
      setSuccess(`Priority updated to ${newPriority}`)
      await openTask(selectedTask.id)
    } catch (e) {
      setError(e.message || 'Update failed')
    } finally {
      setActionLoading(false)
    }
  }

  const submitCreate = async (e) => {
    e && e.preventDefault()
    if (!newRoomId || actionLoading) return
    setActionLoading(true); clearBanners()
    try {
      await createTask(accessToken, {
        hotel_id: user.hotel_id,
        room_id: parseInt(newRoomId, 10),
        status: 'pending',
        priority: newPriority,
        notes: newNotes || null,
      })
      setSuccess('Task created')
      setShowCreate(false)
      setNewRoomId(''); setNewPriority('normal'); setNewNotes('')
      await loadTasks()
    } catch (err) {
      setError(err.message || 'Create failed')
    } finally {
      setActionLoading(false)
    }
  }

  return (
    <div className="housekeeping-page">
      <header className="housekeeping-header">
        <button className="back-btn" onClick={() => onNavigate && onNavigate('dashboard')}>← Back</button>
        <h1>Housekeeping</h1>
        <div className="tabs">
          <button className={tab === 'dashboard' ? 'tab active' : 'tab'} onClick={() => { setTab('dashboard'); setSelectedTask(null) }}>Dashboard</button>
          <button className={tab === 'tasks' ? 'tab active' : 'tab'} onClick={() => { setTab('tasks'); setSelectedTask(null) }}>Tasks</button>
          <button className={tab === 'history' ? 'tab active' : 'tab'} onClick={() => { setTab('history'); setSelectedTask(null) }}>History</button>
          <button className={tab === 'guest' ? 'tab active' : 'tab'} onClick={() => { setTab('guest'); setSelectedTask(null) }}>Guest Requests</button>
          <button className={tab === 'history' ? 'tab active' : 'tab'} onClick={() => { setTab('history'); setSelectedTask(null) }}>History</button>
          <button className={tab === 'guest' ? 'tab active' : 'tab'} onClick={() => { setTab('guest'); setSelectedTask(null) }}>Guest Requests</button>
        </div>
      </header>

      {error && <ErrorState message={error} />}
      {success && <div className="state-success">{success}</div>}

      {tab === 'dashboard' && (
        <div className="dashboard-tab">
          {loading && !dashboard && <div className="state-loading">Loading dashboard…</div>}
          {dashboard && (
            <>
              <div className="stats-grid">
                <div className="stat-card"><div className="stat-value">{dashboard.total_rooms}</div><div className="stat-label">Total rooms</div></div>
                <div className="stat-card stat-yellow"><div className="stat-value">{dashboard.rooms_requiring_cleaning}</div><div className="stat-label">Requiring cleaning</div></div>
                <div className="stat-card stat-blue"><div className="stat-value">{dashboard.rooms_being_cleaned}</div><div className="stat-label">Being cleaned</div></div>
                <div className="stat-card stat-green"><div className="stat-value">{dashboard.rooms_clean_ready}</div><div className="stat-label">Clean ready</div></div>
                <div className="stat-card"><div className="stat-value">{dashboard.rooms_out_of_service}</div><div className="stat-label">Out of service</div></div>
                <div className="stat-card"><div className="stat-value">{dashboard.pending_tasks}</div><div className="stat-label">Pending tasks</div></div>
                <div className="stat-card"><div className="stat-value">{dashboard.in_progress_tasks}</div><div className="stat-label">In progress</div></div>
                <div className="stat-card stat-green"><div className="stat-value">{dashboard.completed_tasks_today}</div><div className="stat-label">Completed today</div></div>
                <div className="stat-card stat-red"><div className="stat-value">{dashboard.overdue_tasks}</div><div className="stat-label">Overdue</div></div>
              </div>
              <div className="as-of">As of {fmtTime(dashboard.as_of)}</div>
            </>
          )}
        </div>
      )}

      {tab === 'tasks' && !selectedTask && (
        <div className="tasks-tab">
          <div className="task-filters">
            <label>Status:
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="">(all)</option>
                {STATUS_OPTIONS.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </label>
            {canUpdate && <button onClick={() => setShowCreate(!showCreate)}>
              {showCreate ? 'Cancel' : '+ New Task'}
            </button>}
          </div>

          {showCreate && (
            <form onSubmit={submitCreate} className="create-form">
              <input type="number" placeholder="Room ID" value={newRoomId}
                     onChange={(e) => setNewRoomId(e.target.value)} required />
              <select value={newPriority} onChange={(e) => setNewPriority(e.target.value)}>
                {PRIORITY_OPTIONS.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
              <input type="text" placeholder="Notes (optional)" value={newNotes}
                     onChange={(e) => setNewNotes(e.target.value)} />
              <button type="submit" disabled={actionLoading}>
                {actionLoading ? 'Creating…' : 'Create'}
              </button>
            </form>
          )}

          {loading && tasks.length === 0 && <LoadingSpinner text="Loading tasks..." />}
          {!loading && tasks.length === 0 && <EmptyState title="No tasks found" description="No housekeeping tasks match the current filter." />}

          <div className="tasks-list">
            {tasks.map((t) => (
              <div key={t.id} className="task-card" onClick={() => openTask(t.id)}>
                <div className="task-title">Task #{t.id} — Room {t.room_number}</div>
                <div className="task-meta">
                  <span className={`status-badge status-${t.status}`}>{t.status}</span>
                  <span className={`priority-badge priority-${t.priority}`}>{t.priority}</span>
                  {t.assigned_user_id && <span>assigned to user #{t.assigned_user_id}</span>}
                  <span>{fmtTime(t.created_at)}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

            {tab === 'guest' && (
        <div className="space-y-4">
          <h3 className="font-bold text-slate-800">Incoming Guest Requests</h3>
          {guestRequests.length === 0 && <p className="text-slate-500">No pending requests.</p>}
          {guestRequests.map(req => (
            <div key={req.id} className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
              <div className="flex justify-between items-center mb-2">
                <span className="font-bold text-slate-800">Room {req.room_id}</span>
                <span className={`text-xs px-2 py-1 rounded font-bold ${req.status === 'resolved' ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'}`}>{req.status.toUpperCase()}</span>
              </div>
              <p className="text-sm text-slate-700 mb-3">{req.message}</p>
              {req.reply_message ? (
                <div className="bg-slate-50 p-3 rounded text-sm text-slate-600 border border-slate-100">
                  <strong>Your Reply:</strong> {req.reply_message}
                </div>
              ) : (
                <div className="flex gap-2">
                  <input 
                    type="text" 
                    placeholder="Type reply..." 
                    value={replyText[req.id] || ''} 
                    onChange={(e) => setReplyText({...replyText, [req.id]: e.target.value})}
                    className="flex-1 px-3 py-2 border rounded-lg text-sm" 
                  />
                  <button 
                    onClick={async () => {
                      try {
                        await replyToRequest(accessToken, req.id, { reply_message: replyText[req.id], status: 'resolved' })
                        loadGuestRequests()
                      } catch (e) { alert(e.message) }
                    }}
                    className="bg-brand text-white px-4 py-2 rounded-lg text-sm font-medium"
                  >
                    Reply
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === 'history' && (
        <div className="history-tab">
          {loading && generalHistory.length === 0 && <div className="state-loading">Loading history…</div>}
          {!loading && generalHistory.length === 0 && <div className="state-empty">No housekeeping activity yet.</div>}
          {generalHistory.length > 0 && (
            <table className="history-table">
              <thead><tr><th>Time</th><th>Event</th><th>Actor</th><th>Resource</th></tr></thead>
              <tbody>
                {generalHistory.map((h) => (
                  <tr key={h.id}>
                    <td>{fmtTime(h.created_at)}</td>
                    <td><span className="event-badge">{h.event_type}</span></td>
                    <td>{h.actor_user_id ?? '—'}</td>
                    <td>{h.resource_type ? `${h.resource_type} #${h.resource_ref}` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

            {tab === 'guest' && (
        <div className="space-y-4">
          <h3 className="font-bold text-slate-800">Incoming Guest Requests</h3>
          {guestRequests.length === 0 && <p className="text-slate-500">No pending requests.</p>}
          {guestRequests.map(req => (
            <div key={req.id} className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
              <div className="flex justify-between items-center mb-2">
                <span className="font-bold text-slate-800">Room {req.room_id}</span>
                <span className={`text-xs px-2 py-1 rounded font-bold ${req.status === 'resolved' ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'}`}>{req.status.toUpperCase()}</span>
              </div>
              <p className="text-sm text-slate-700 mb-3">{req.message}</p>
              {req.reply_message ? (
                <div className="bg-slate-50 p-3 rounded text-sm text-slate-600 border border-slate-100">
                  <strong>Your Reply:</strong> {req.reply_message}
                </div>
              ) : (
                <div className="flex gap-2">
                  <input 
                    type="text" 
                    placeholder="Type reply..." 
                    value={replyText[req.id] || ''} 
                    onChange={(e) => setReplyText({...replyText, [req.id]: e.target.value})}
                    className="flex-1 px-3 py-2 border rounded-lg text-sm" 
                  />
                  <button 
                    onClick={async () => {
                      try {
                        await replyToRequest(accessToken, req.id, { reply_message: replyText[req.id], status: 'resolved' })
                        loadGuestRequests()
                      } catch (e) { alert(e.message) }
                    }}
                    className="bg-brand text-white px-4 py-2 rounded-lg text-sm font-medium"
                  >
                    Reply
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === 'history' && (
        <div className="history-tab">
          {loading && generalHistory.length === 0 && <div className="state-loading">Loading history…</div>}
          {!loading && generalHistory.length === 0 && <div className="state-empty">No housekeeping activity yet.</div>}
          {generalHistory.length > 0 && (
            <table className="history-table">
              <thead><tr><th>Time</th><th>Event</th><th>Actor</th><th>Resource</th></tr></thead>
              <tbody>
                {generalHistory.map((h) => (
                  <tr key={h.id}>
                    <td>{fmtTime(h.created_at)}</td>
                    <td><span className="event-badge">{h.event_type}</span></td>
                    <td>{h.actor_user_id ?? '—'}</td>
                    <td>{h.resource_type ? `${h.resource_type} #${h.resource_ref}` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {selectedTask && (
        <div className="task-detail">
          <button className="back-btn" onClick={() => setSelectedTask(null)}>← Back to tasks</button>
          <h2>Task #{selectedTask.id}</h2>
          <div className="detail-grid">
            <div><strong>Room:</strong> {selectedTask.room_number} (id: {selectedTask.room_id})</div>
            <div><strong>Status:</strong> <span className={`status-badge status-${selectedTask.status}`}>{selectedTask.status}</span></div>
            <div><strong>Priority:</strong> <span className={`priority-badge priority-${selectedTask.priority}`}>{selectedTask.priority}</span></div>
            <div><strong>Assigned:</strong> {selectedTask.assigned_user_id ?? '—'}</div>
            <div><strong>Notes:</strong> {selectedTask.notes || '—'}</div>
            <div><strong>Created:</strong> {fmtTime(selectedTask.created_at)}</div>
            <div><strong>Updated:</strong> {fmtTime(selectedTask.updated_at)}</div>
          </div>

          {canUpdate && <div className="actions">
            <div className="action-row">
              <strong>Status:</strong>
              {STATUS_OPTIONS.map((s) => (
                <button key={s}
                        disabled={actionLoading || selectedTask.status === s}
                        onClick={() => updateStatus(s)}
                        className={selectedTask.status === s ? 'btn-active' : 'btn-inline'}>
                  {s}
                </button>
              ))}
            </div>
            <div className="action-row">
              <strong>Priority:</strong>
              {PRIORITY_OPTIONS.map((p) => (
                <button key={p}
                        disabled={actionLoading || selectedTask.priority === p}
                        onClick={() => updatePriority(p)}
                        className={selectedTask.priority === p ? 'btn-active' : 'btn-inline'}>
                  {p}
                </button>
              ))}
            </div>
          </div>}

          <h3>History</h3>
          {taskHistory.length === 0 && <div className="state-empty">No history yet.</div>}
          {taskHistory.length > 0 && (
            <table className="history-table">
              <thead><tr><th>Time</th><th>Event</th><th>Actor</th></tr></thead>
              <tbody>
                {taskHistory.map((h) => (
                  <tr key={h.id}>
                    <td>{fmtTime(h.created_at)}</td>
                    <td><span className="event-badge">{h.event_type}</span></td>
                    <td>{h.actor_user_id ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  )
}

export default Housekeeping
