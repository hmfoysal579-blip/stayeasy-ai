import { useState, useEffect, useCallback } from 'react'
import { getStats, listComplaints, updateComplaint, listFeedback } from '../../services/guestExperience'
import { hasPermission } from '../../utils/permissions'
import { LoadingSpinner, ErrorState, EmptyState } from '../../components/ui'

function fmtTime(iso) { if (!iso) return '—'; try { return new Date(iso).toLocaleString() } catch { return iso } }

export default function GuestExperience({ accessToken, user }) {
  const canUpdate = hasPermission(user?.role, 'guest.update');
  const [tab, setTab] = useState('dashboard')
  const [stats, setStats] = useState(null)
  const [complaints, setComplaints] = useState([])
  const [feedback, setFeedback] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  
  // Note state
  const [noteText, setNoteText] = useState({})
  const [resolutionText, setResolutionText] = useState({})

  const loadStats = useCallback(async () => {
    setLoading(true); setError(null)
    try { setStats(await getStats(accessToken)) } 
    catch (e) { setError(e.message) } 
    finally { setLoading(false) }
  }, [accessToken])

  const loadComplaints = useCallback(async () => {
    setLoading(true); setError(null)
    try { setComplaints(await listComplaints(accessToken) || []) } 
    catch (e) { setError(e.message) } 
    finally { setLoading(false) }
  }, [accessToken])

  const loadFeedback = useCallback(async () => {
    setLoading(true); setError(null)
    try { setFeedback(await listFeedback(accessToken) || []) } 
    catch (e) { setError(e.message) } 
    finally { setLoading(false) }
  }, [accessToken])

  useEffect(() => {
    if (tab === 'dashboard') loadStats()
    else if (tab === 'complaints') loadComplaints()
    else if (tab === 'feedback') loadFeedback()
  }, [tab, loadStats, loadComplaints, loadFeedback])

  const handleUpdateComplaint = async (id, payload) => {
    try {
      await updateComplaint(accessToken, id, payload)
      loadComplaints()
      alert("Complaint updated!")
    } catch (e) { alert(e.message) }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between border-b pb-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Guest Experience</h1>
          <p className="text-slate-500 text-sm mt-1">Manage guest requests, complaints, and feedback</p>
        </div>
        <div className="flex gap-2 bg-slate-100 p-1 rounded-lg">
          <button onClick={() => setTab('dashboard')} className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${tab === 'dashboard' ? 'bg-white shadow text-brand' : 'text-slate-600 hover:text-slate-900'}`}>Dashboard</button>
          <button onClick={() => setTab('complaints')} className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${tab === 'complaints' ? 'bg-white shadow text-brand' : 'text-slate-600 hover:text-slate-900'}`}>Complaints</button>
          <button onClick={() => setTab('feedback')} className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${tab === 'feedback' ? 'bg-white shadow text-brand' : 'text-slate-600 hover:text-slate-900'}`}>Feedback</button>
        </div>
      </div>

      {error && <div className="mb-4"><ErrorState message={error} /></div>}

      {tab === 'dashboard' && stats && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4">
          {[
            { label: 'Total Requests', val: stats.total_requests, color: 'text-slate-800' },
            { label: 'Open Complaints', val: stats.open_complaints, color: 'text-amber-600' },
            { label: 'High Priority', val: stats.high_priority_complaints, color: 'text-red-600' },
            { label: 'Avg Rating', val: stats.average_rating + ' ★', color: 'text-yellow-500' },
            { label: 'Total Feedback', val: stats.total_feedback, color: 'text-green-600' }
          ].map((kpi, i) => (
            <div key={i} className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">{kpi.label}</p>
              <p className={`text-3xl font-bold ${kpi.color}`}>{kpi.val}</p>
            </div>
          ))}
        </div>
      )}

      {tab === 'complaints' && (
        <div className="space-y-4">
          {complaints.map(c => (
            <div key={c.id} className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
              <div className="flex justify-between items-start mb-3">
                <div className="flex items-center gap-3">
                  <span className="font-bold text-slate-800">Complaint #{c.id}</span>
                  <span className="text-xs font-semibold bg-slate-100 text-slate-600 px-2 py-1 rounded">Room {c.room_id || 'N/A'}</span>
                  <span className={`text-xs font-bold px-2 py-1 rounded uppercase ${c.severity === 'high' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'}`}>{c.severity}</span>
                  <span className={`text-xs font-bold px-2 py-1 rounded uppercase ${c.status === 'closed' ? 'bg-green-100 text-green-700' : 'bg-blue-100 text-blue-700'}`}>{c.status}</span>
                </div>
                <span className="text-sm text-slate-500">{fmtTime(c.created_at)}</span>
              </div>
              
              <p className="text-slate-700 bg-slate-50 p-3 rounded mb-4">{c.description}</p>
              
              {canUpdate && c.status !== 'closed' && (
                <div className="grid grid-cols-2 gap-4 pt-4 border-t border-slate-100">
                  <div>
                    <label className="block text-xs font-semibold text-slate-500 mb-1">Internal Note</label>
                    <div className="flex gap-2">
                      <input type="text" placeholder="Add note..." value={noteText[c.id] || ''} onChange={e => setNoteText({...noteText, [c.id]: e.target.value})} className="flex-1 px-3 py-1.5 border rounded text-sm" />
                      <button onClick={() => handleUpdateComplaint(c.id, { internal_notes: noteText[c.id] })} className="bg-slate-200 text-slate-700 px-3 py-1.5 rounded text-sm hover:bg-slate-300">Save Note</button>
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-500 mb-1">Resolution (closes complaint)</label>
                    <div className="flex gap-2">
                      <input type="text" placeholder="How was it resolved?" value={resolutionText[c.id] || ''} onChange={e => setResolutionText({...resolutionText, [c.id]: e.target.value})} className="flex-1 px-3 py-1.5 border rounded text-sm" />
                      <button onClick={() => handleUpdateComplaint(c.id, { status: 'closed', resolution_details: resolutionText[c.id] })} className="bg-brand text-white px-3 py-1.5 rounded text-sm hover:bg-brand-dark">Close</button>
                    </div>
                  </div>
                </div>
              )}

              {c.internal_notes && <p className="text-xs text-slate-500 mt-3">Last internal note: {c.internal_notes}</p>}
              {c.resolution_details && <p className="text-xs text-green-600 mt-3 font-medium">Resolution: {c.resolution_details}</p>}
            </div>
          ))}
          {complaints.length === 0 && <p className="text-slate-500 text-center py-8">No complaints found.</p>}
        </div>
      )}

      {tab === 'feedback' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold">
              <tr><th className="px-6 py-3">Date</th><th className="px-6 py-3">Room</th><th className="px-6 py-3">Rating</th><th className="px-6 py-3">Comments</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {feedback.map(f => (
                <tr key={f.id}>
                  <td className="px-6 py-4 text-slate-500">{fmtTime(f.created_at)}</td>
                  <td className="px-6 py-4 font-medium text-slate-800">{f.room_id || '—'}</td>
                  <td className="px-6 py-4 text-yellow-500 font-bold">{f.rating} ★</td>
                  <td className="px-6 py-4 text-slate-600">{f.comments || 'No comments'}</td>
                </tr>
              ))}
              {feedback.length === 0 && <tr><td colSpan="4" className="px-6 py-8 text-center text-slate-500">No feedback yet.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
