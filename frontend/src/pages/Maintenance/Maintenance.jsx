import { useState, useEffect, useCallback } from 'react'
import { getDashboard, listTasks, getTask, updateTask, createTask, getTaskHistory } from '../../services/maintenance'
import { listRequests, replyToRequest } from '../../services/guestRequests'
import { hasPermission } from '../../utils/permissions'
import { LoadingSpinner, ErrorState } from '../../components/ui'

function fmtTime(iso) { if (!iso) return '—'; try { return new Date(iso).toLocaleString() } catch { return iso } }

export default function Maintenance({ user, accessToken }) {
  const canUpdate = hasPermission(user?.role, 'maintenance.update');
  const [tab, setTab] = useState('dashboard')
  const [dashboard, setDashboard] = useState(null)
  const [tasks, setTasks] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [success, setSuccess] = useState(null)
  const [statusFilter, setStatusFilter] = useState('')
  const [selectedTask, setSelectedTask] = useState(null)
  const [taskHistory, setTaskHistory] = useState([])
  const [guestRequests, setGuestRequests] = useState([])
  const [replyText, setReplyText] = useState({})
  const [actionLoading, setActionLoading] = useState(false)
  const [showCreate, setShowCreate] = useState(false)
  const [newRoomId, setNewRoomId] = useState('')
  const [newPriority, setNewPriority] = useState('normal')
  const [newNotes, setNewNotes] = useState('')

  const clearBanners = () => { setError(null); setSuccess(null) }

  const loadDashboard = useCallback(async () => {
    clearBanners(); setLoading(true)
    try { setDashboard(await getDashboard(accessToken)) } catch (e) { setError(e.message) } finally { setLoading(false) }
  }, [accessToken])

  const loadGuestRequests = useCallback(async () => {
    setLoading(true)
    try { setGuestRequests(await listRequests(accessToken, { department: 'maintenance' }) || []) } catch (e) { setError(e.message) } finally { setLoading(false) }
  }, [accessToken])

  const loadTasks = useCallback(async () => {
    setLoading(true)
    try { setTasks(await listTasks(accessToken, { status: statusFilter }) || []) } catch (e) { setError(e.message) } finally { setLoading(false) }
  }, [accessToken, statusFilter])

  useEffect(() => { if (tab === 'dashboard') loadDashboard(); else if (tab === 'tasks') loadTasks()
    else if (tab === 'guest') loadGuestRequests() }, [tab, loadDashboard, loadTasks])

  const openTask = async (id) => {
    clearBanners(); setLoading(true)
    try {
      const [detail, hist] = await Promise.all([getTask(accessToken, id), getTaskHistory(accessToken, id)])
      setSelectedTask(detail); setTaskHistory(hist.items || [])
    } catch (e) { setError(e.message) } finally { setLoading(false) }
  }

  const updateStatus = async (newStatus) => {
    if (!selectedTask || actionLoading) return
    setActionLoading(true); clearBanners()
    try {
      await updateTask(accessToken, selectedTask.id, { status: newStatus })
      setSuccess(`Status updated to ${newStatus}`); await openTask(selectedTask.id); await loadTasks()
    } catch (e) { setError(e.message) } finally { setActionLoading(false) }
  }

  const updatePriority = async (newPriority) => {
    if (!selectedTask || actionLoading) return
    setActionLoading(true); clearBanners()
    try {
      await updateTask(accessToken, selectedTask.id, { priority: newPriority })
      setSuccess(`Priority updated to ${newPriority}`); await openTask(selectedTask.id)
    } catch (e) { setError(e.message) } finally { setActionLoading(false) }
  }

  const submitCreate = async (e) => {
    e.preventDefault(); if (!newRoomId || actionLoading) return
    setActionLoading(true); clearBanners()
    try {
      await createTask(accessToken, { hotel_id: user.hotel_id, room_id: parseInt(newRoomId), status: 'pending', priority: newPriority, notes: newNotes || null })
      setSuccess('Task created'); setShowCreate(false); setNewRoomId(''); setNewPriority('normal'); setNewNotes(''); await loadTasks()
    } catch (err) { setError(err.message) } finally { setActionLoading(false) }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between border-b pb-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Maintenance</h1>
          <p className="text-slate-500 text-sm mt-1">Manage facility repair requests and tasks</p>
        </div>
        <div className="flex gap-2 bg-slate-100 p-1 rounded-lg">
          <button onClick={() => { setTab('dashboard'); setSelectedTask(null) }} className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${tab === 'dashboard' ? 'bg-white shadow text-brand' : 'text-slate-600 hover:text-slate-900'}`}>Dashboard</button>
          <button onClick={() => { setTab('tasks'); setSelectedTask(null) }} className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${tab === 'tasks' ? 'bg-white shadow text-brand' : 'text-slate-600 hover:text-slate-900'}`}>Tasks</button>
        </div>
      </div>

      {error && <div className="mb-4"><ErrorState message={error} /></div>}
      {success && <div className="p-4 bg-green-50 text-green-700 rounded-lg border border-green-200">{success}</div>}

      {tab === 'dashboard' && dashboard && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-4">
            {[
              { label: 'Total Tasks', val: dashboard.total_tasks, color: 'text-slate-800' },
              { label: 'Pending', val: dashboard.pending_tasks, color: 'text-amber-600' },
              { label: 'In Progress', val: dashboard.in_progress_tasks, color: 'text-blue-600' },
              { label: 'Completed Today', val: dashboard.completed_tasks_today, color: 'text-green-600' },
              { label: 'Urgent', val: dashboard.urgent_tasks, color: 'text-red-600' },
              { label: 'Rooms Blocked', val: dashboard.rooms_in_maintenance, color: 'text-purple-600' }
            ].map((kpi, i) => (
              <div key={i} className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">{kpi.label}</p>
                <p className={`text-3xl font-bold ${kpi.color}`}>{kpi.val}</p>
              </div>
            ))}
          </div>
        </div>
      )}

            {tab === 'guest' && (
        <div className="space-y-4">
          <h3 className="font-bold text-slate-800">Incoming Guest Maintenance Requests</h3>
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

      {tab === 'tasks' && !selectedTask && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex justify-between items-center bg-slate-50">
            <div className="flex items-center gap-3">
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white">
                <option value="">All Statuses</option>
                <option value="pending">Pending</option>
                <option value="in_progress">In Progress</option>
                <option value="completed">Completed</option>
              </select>
            </div>
            {canUpdate && <button onClick={() => setShowCreate(!showCreate)} className="bg-brand text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-brand-dark transition-colors">+ New Task</button>}
          </div>

          {showCreate && (
            <form onSubmit={submitCreate} className="p-4 border-b border-slate-200 bg-slate-50 flex gap-3 flex-wrap items-center">
              <input type="number" placeholder="Room ID" value={newRoomId} onChange={e => setNewRoomId(e.target.value)} required className="px-3 py-2 border rounded-lg text-sm w-32" />
              <select value={newPriority} onChange={e => setNewPriority(e.target.value)} className="px-3 py-2 border rounded-lg text-sm">
                <option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option>
              </select>
              <input type="text" placeholder="Notes (optional)" value={newNotes} onChange={e => setNewNotes(e.target.value)} className="px-3 py-2 border rounded-lg text-sm flex-1" />
              <button type="submit" disabled={actionLoading} className="bg-green-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50">Save</button>
            </form>
          )}

          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold">
              <tr><th className="px-6 py-3">Task</th><th className="px-6 py-3">Room</th><th className="px-6 py-3">Priority</th><th className="px-6 py-3">Status</th><th className="px-6 py-3">Created</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {tasks.map(t => (
                <tr key={t.id} className="hover:bg-slate-50 cursor-pointer" onClick={() => openTask(t.id)}>
                  <td className="px-6 py-4 font-medium text-slate-800">#{t.id}</td>
                  <td className="px-6 py-4">{t.room_number || t.room_id}</td>
                  <td className="px-6 py-4"><span className={`px-2 py-1 rounded text-xs font-semibold ${t.priority === 'urgent' ? 'bg-red-100 text-red-700' : t.priority === 'high' ? 'bg-orange-100 text-orange-700' : 'bg-slate-100 text-slate-700'}`}>{t.priority.toUpperCase()}</span></td>
                  <td className="px-6 py-4"><span className={`px-2 py-1 rounded text-xs font-semibold ${t.status === 'completed' ? 'bg-green-100 text-green-700' : t.status === 'in_progress' ? 'bg-blue-100 text-blue-700' : 'bg-amber-100 text-amber-700'}`}>{t.status.replace('_', ' ').toUpperCase()}</span></td>
                  <td className="px-6 py-4 text-slate-500">{fmtTime(t.created_at)}</td>
                </tr>
              ))}
              {tasks.length === 0 && !loading && <tr><td colSpan="5" className="px-6 py-12 text-center text-slate-500">No maintenance tasks found.</td></tr>}
            </tbody>
          </table>
        </div>
      )}

      {selectedTask && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold text-slate-800">Task #{selectedTask.id}</h2>
            <button onClick={() => setSelectedTask(null)} className="text-sm font-medium text-brand hover:underline">← Back to list</button>
          </div>
          
          <div className="grid grid-cols-2 md:grid-cols-4 gap-6 bg-slate-50 p-4 rounded-lg">
            <div><p className="text-xs text-slate-500 font-semibold mb-1">Room</p><p className="font-medium text-slate-800">{selectedTask.room_number} (ID: {selectedTask.room_id})</p></div>
            <div><p className="text-xs text-slate-500 font-semibold mb-1">Created</p><p className="font-medium text-slate-800">{fmtTime(selectedTask.created_at)}</p></div>
            <div><p className="text-xs text-slate-500 font-semibold mb-1">Assigned To</p><p className="font-medium text-slate-800">{selectedTask.assigned_user_id || 'Unassigned'}</p></div>
            <div><p className="text-xs text-slate-500 font-semibold mb-1">Notes</p><p className="font-medium text-slate-800">{selectedTask.notes || '—'}</p></div>
          </div>

          {canUpdate && <div className="space-y-4">
            <div className="flex items-center gap-4">
              <span className="text-sm font-bold text-slate-700 w-20">Status:</span>
              <div className="flex gap-2">
                {['pending', 'in_progress', 'completed'].map(s => (
                  <button key={s} disabled={actionLoading || selectedTask.status === s} onClick={() => updateStatus(s)} className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${selectedTask.status === s ? 'bg-brand text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{s.replace('_', ' ')}</button>
                ))}
              </div>
            </div>
            <div className="flex items-center gap-4">
              <span className="text-sm font-bold text-slate-700 w-20">Priority:</span>
              <div className="flex gap-2">
                {['low', 'normal', 'high', 'urgent'].map(p => (
                  <button key={p} disabled={actionLoading || selectedTask.priority === p} onClick={() => updatePriority(p)} className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${selectedTask.priority === p ? 'bg-brand text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{p}</button>
                ))}
              </div>
            </div>
          </div>}

          <div className="pt-4 border-t border-slate-200">
            <h3 className="font-bold text-slate-800 mb-4">History</h3>
            <div className="space-y-3">
              {taskHistory.map(h => (
                <div key={h.id} className="flex items-start gap-3 text-sm">
                  <div className="w-2 h-2 rounded-full bg-brand mt-1.5 shrink-0"></div>
                  <div>
                    <p className="font-medium text-slate-800">{h.event_type.replace('maintenance.', '').replace('_', ' ')}</p>
                    <p className="text-xs text-slate-500">{fmtTime(h.created_at)} • Actor ID: {h.actor_user_id || 'System'}</p>
                  </div>
                </div>
              ))}
              {taskHistory.length === 0 && <p className="text-sm text-slate-500">No history recorded.</p>}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
