import { useState, useEffect, useCallback } from 'react'
import {
  listConfirmations,
  getConfirmation,
  approveConfirmation,
  rejectConfirmation,
} from '../../services/confirmations'
import './Confirmations.css'

function formatTime(iso) {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleString()
  } catch {
    return iso
  }
}

function Confirmations({ user, accessToken, onNavigate }) {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)
  const [actionLoading, setActionLoading] = useState(false)
  const [actionError, setActionError] = useState(null)
  const [actionSuccess, setActionSuccess] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await listConfirmations(accessToken)
      setItems(data.items || [])
    } catch (e) {
      setError(e.message || 'Failed to load confirmations')
    } finally {
      setLoading(false)
    }
  }, [accessToken])

  useEffect(() => { load() }, [load])

  const handleSelect = async (id) => {
    setActionError(null); setActionSuccess(null)
    try {
      const data = await getConfirmation(accessToken, id)
      setSelected(data)
    } catch (e) {
      setError(e.message || 'Failed to load details')
    }
  }

  const handleApprove = async (id) => {
    if (actionLoading) return
    setActionLoading(true); setActionError(null); setActionSuccess(null)
    try {
      const result = await approveConfirmation(accessToken, id)
      setActionSuccess(`Approved: ${result.message}`)
      setSelected(null)
      await load()
    } catch (e) {
      setActionError(e.message || 'Approval failed')
    } finally {
      setActionLoading(false)
    }
  }

  const handleReject = async (id) => {
    if (actionLoading) return
    setActionLoading(true); setActionError(null); setActionSuccess(null)
    try {
      const result = await rejectConfirmation(accessToken, id)
      setActionSuccess(`Rejected: ${result.message}`)
      setSelected(null)
      await load()
    } catch (e) {
      setActionError(e.message || 'Rejection failed')
    } finally {
      setActionLoading(false)
    }
  }

  return (
    <div className="confirmations-page">
      <header className="confirmations-header">
        <button className="back-btn" onClick={() => onNavigate && onNavigate('dashboard')}>
          ← Back to Dashboard
        </button>
        <h1>Pending Action Confirmations</h1>
        <button className="refresh-btn" onClick={load} disabled={loading}>
          {loading ? 'Loading…' : 'Refresh'}
        </button>
      </header>

      {error && <div className="state-error">Error: {error}</div>}
      {actionError && <div className="state-error">Error: {actionError}</div>}
      {actionSuccess && <div className="state-success">{actionSuccess}</div>}

      {!selected && (
        <div className="confirmations-list">
          {loading && items.length === 0 && (
            <div className="state-loading">Loading pending confirmations…</div>
          )}
          {!loading && items.length === 0 && !error && (
            <div className="state-empty">
              <h2>No pending confirmations</h2>
              <p>When the AI proposes an action, it will appear here for your review.</p>
            </div>
          )}
          {items.map((c) => (
            <div key={c.id} className="confirmation-card" onClick={() => handleSelect(c.id)}>
              <div className="card-title">{c.summary.title}</div>
              <div className="card-meta">
                <span className={`status-badge status-${c.status}`}>{c.status}</span>
                <span className="card-time">Created {formatTime(c.created_at)}</span>
                {c.expires_at && (
                  <span className="card-time">Expires {formatTime(c.expires_at)}</span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {selected && (
        <div className="confirmation-detail">
          <h2>{selected.summary.title}</h2>
          <div className="detail-status">
            <span className={`status-badge status-${selected.status}`}>{selected.status}</span>
          </div>
          <table className="detail-changes">
            <thead><tr><th>Field</th><th>Proposed value</th></tr></thead>
            <tbody>
              {selected.summary.changes.map((ch, i) => (
                <tr key={i}><td>{ch.field}</td><td>{String(ch.value)}</td></tr>
              ))}
            </tbody>
          </table>
          <div className="detail-timestamps">
            <div>Created: {formatTime(selected.created_at)}</div>
            <div>Expires: {formatTime(selected.expires_at)}</div>
            {selected.decided_at && <div>Decided: {formatTime(selected.decided_at)}</div>}
            {selected.executed_at && <div>Executed: {formatTime(selected.executed_at)}</div>}
          </div>

          {selected.is_pending && (
            <div className="detail-actions">
              <button className="approve-btn" disabled={actionLoading} onClick={() => handleApprove(selected.id)}>
                {actionLoading ? 'Processing…' : 'Approve and Execute'}
              </button>
              <button className="reject-btn" disabled={actionLoading} onClick={() => handleReject(selected.id)}>
                {actionLoading ? 'Processing…' : 'Reject'}
              </button>
            </div>
          )}
          {!selected.is_pending && (
            <button className="back-btn" onClick={() => setSelected(null)}>Back to list</button>
          )}
        </div>
      )}
    </div>
  )
}

export default Confirmations
