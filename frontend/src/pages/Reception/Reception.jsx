import { useState, useEffect, useCallback } from 'react'
import {
  getDashboard,
  searchReservations,
  getReservationDetail,
  getAvailableRooms,
  checkIn,
  checkOut,
  assignRoom,
  getHistory,
} from '../../services/reception'
import './Reception.css'
import { hasPermission } from '../../utils/permissions'
import { LoadingSpinner, ErrorState, EmptyState } from '../../components/ui'

function fmtTime(iso) {
  if (!iso) return '—'
  try { return new Date(iso).toLocaleString() } catch { return iso }
}

function Reception({ user, accessToken, onNavigate }) {
  const canUpdate = hasPermission(user?.role, 'reservation.update');
  const [tab, setTab] = useState('dashboard')
  const [dashboard, setDashboard] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [success, setSuccess] = useState(null)

  // Search state
  const [searchQuery, setSearchQuery] = useState('')
  const [results, setResults] = useState([])

  // Selected reservation state
  const [selected, setSelected] = useState(null)
  const [availableRooms, setAvailableRooms] = useState([])
  const [roomChoice, setRoomChoice] = useState('')
  const [actionLoading, setActionLoading] = useState(false)

  // History
  const [history, setHistory] = useState([])

  const clearBanners = () => { setError(null); setSuccess(null) }

  const loadDashboard = useCallback(async () => {
    clearBanners()
    setLoading(true)
    try {
      const data = await getDashboard(accessToken)
      setDashboard(data)
    } catch (e) {
      setError(e.message || 'Failed to load dashboard')
    } finally {
      setLoading(false)
    }
  }, [accessToken])

  const loadHistory = useCallback(async () => {
    try {
      const data = await getHistory(accessToken)
      setHistory(data.items || [])
    } catch (e) {
      setError(e.message || 'Failed to load history')
    }
  }, [accessToken])

  useEffect(() => {
    if (tab === 'dashboard') loadDashboard()
    else if (tab === 'history') loadHistory()
  }, [tab, loadDashboard, loadHistory])

  const handleSearch = async (e) => {
    if (e) e.preventDefault()
    clearBanners(); setLoading(true)
    try {
      const rows = await searchReservations(accessToken, { q: searchQuery, limit: 30 })
      setResults(rows)
    } catch (err) {
      setError(err.message || 'Search failed')
    } finally {
      setLoading(false)
    }
  }

  const openReservation = async (id) => {
    clearBanners(); setLoading(true)
    try {
      const [detail, rooms] = await Promise.all([
        getReservationDetail(accessToken, id),
        getAvailableRooms(accessToken),
      ])
      setSelected(detail)
      setAvailableRooms(rooms.items || [])
      setRoomChoice('')
    } catch (err) {
      setError(err.message || 'Failed to load reservation')
    } finally {
      setLoading(false)
    }
  }

  const doCheckin = async () => {
    if (!selected || actionLoading) return
    setActionLoading(true); clearBanners()
    try {
      const out = await checkIn(accessToken, selected.id)
      setSuccess(out.message)
      await openReservation(selected.id)
      await loadDashboard()
    } catch (err) {
      setError(err.message || 'Check-in failed')
    } finally {
      setActionLoading(false)
    }
  }

  const doCheckout = async () => {
    if (!selected || actionLoading) return
    setActionLoading(true); clearBanners()
    try {
      const out = await checkOut(accessToken, selected.id)
      setSuccess(out.message)
      await openReservation(selected.id)
      await loadDashboard()
    } catch (err) {
      setError(err.message || 'Check-out failed')
    } finally {
      setActionLoading(false)
    }
  }

  const doAssign = async () => {
    if (!selected || !roomChoice || actionLoading) return
    setActionLoading(true); clearBanners()
    try {
      const out = await assignRoom(accessToken, selected.id, parseInt(roomChoice, 10))
      setSuccess(out.message)
      setRoomChoice('')
      await openReservation(selected.id)
    } catch (err) {
      setError(err.message || 'Room assignment failed')
    } finally {
      setActionLoading(false)
    }
  }

  const canCheckin = selected
    && selected.status === 'confirmed'
    && !selected.checked_in_at
    && !selected.checked_out_at

  const canCheckout = selected
    && selected.checked_in_at
    && !selected.checked_out_at

  const canAssign = selected
    && !selected.checked_in_at
    && (selected.status === 'pending' || selected.status === 'confirmed')

  return (
    <div className="reception-page">
      <header className="reception-header">
        <button className="back-btn" onClick={() => onNavigate && onNavigate('dashboard')}>
          ← Back
        </button>
        <h1>Reception</h1>
        <div className="tabs">
          <button className={tab === 'dashboard' ? 'tab active' : 'tab'} onClick={() => { setTab('dashboard'); setSelected(null) }}>Dashboard</button>
          <button className={tab === 'search' ? 'tab active' : 'tab'} onClick={() => { setTab('search'); setSelected(null) }}>Search</button>
          <button className={tab === 'history' ? 'tab active' : 'tab'} onClick={() => { setTab('history'); setSelected(null) }}>History</button>
        </div>
      </header>

      {error && <ErrorState message={error} />}
      {success && <div className="state-success">{success}</div>}

      {tab === 'dashboard' && (
        <div className="dashboard-tab">
          {loading && !dashboard && <LoadingSpinner text="Loading dashboard..." />}
          {dashboard && (
            <>
              <div className="stats-grid">
                <div className="stat-card"><div className="stat-value">{dashboard.arrivals_today}</div><div className="stat-label">Arrivals today</div></div>
                <div className="stat-card"><div className="stat-value">{dashboard.departures_today}</div><div className="stat-label">Departures today</div></div>
                <div className="stat-card"><div className="stat-value">{dashboard.currently_checked_in}</div><div className="stat-label">Currently checked in</div></div>
                <div className="stat-card"><div className="stat-value">{dashboard.pending_checkin}</div><div className="stat-label">Pending check-in</div></div>
                <div className="stat-card stat-green"><div className="stat-value">{dashboard.rooms_available}</div><div className="stat-label">Rooms available</div></div>
                <div className="stat-card stat-blue"><div className="stat-value">{dashboard.rooms_occupied}</div><div className="stat-label">Rooms occupied</div></div>
                <div className="stat-card stat-yellow"><div className="stat-value">{dashboard.rooms_need_attention}</div><div className="stat-label">Rooms need attention</div></div>
              </div>
              <div className="as-of">As of {fmtTime(dashboard.as_of)}</div>
            </>
          )}
        </div>
      )}

      {tab === 'search' && (
        <div className="search-tab">
          <form onSubmit={handleSearch} className="search-form">
            <input
              type="text"
              placeholder="Search by guest name, room number, or reservation ID"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <button type="submit" disabled={loading}>{loading ? 'Searching…' : 'Search'}</button>
          </form>

          {!selected && (
            <div className="results-list">
              {loading && results.length === 0 && <div className="state-loading">Searching…</div>}
              {!loading && results.length === 0 && <EmptyState title="No reservations" description="No reservations match your search." />}
              {results.map((r) => (
                <div key={r.id} className="result-card" onClick={() => openReservation(r.id)}>
                  <div className="result-title">#{r.id} — {r.guest_first_name} {r.guest_last_name}</div>
                  <div className="result-meta">
                    <span>Room {r.room_number}</span>
                    <span>{r.arrival_date} → {r.departure_date} ({r.nights}n)</span>
                    <span className={`status-badge status-${r.status}`}>{r.status}</span>
                    {r.checked_in_at && !r.checked_out_at && <span className="tag-checkin">checked in</span>}
                    {r.checked_out_at && <span className="tag-checkout">checked out</span>}
                  </div>
                </div>
              ))}
            </div>
          )}

          {selected && (
            <div className="reservation-detail">
              <button className="back-btn" onClick={() => setSelected(null)}>← Back to results</button>
              <h2>Reservation #{selected.id}</h2>
              <div className="detail-grid">
                <div><strong>Guest:</strong> {selected.guest_first_name} {selected.guest_last_name}</div>
                <div><strong>Room:</strong> {selected.room_number}</div>
                <div><strong>Arrival:</strong> {selected.arrival_date}</div>
                <div><strong>Departure:</strong> {selected.departure_date} ({selected.nights}n)</div>
                <div><strong>Status:</strong> <span className={`status-badge status-${selected.status}`}>{selected.status}</span></div>
                <div><strong>Total:</strong> {selected.total_price} {selected.currency}</div>
                <div><strong>Checked in:</strong> {fmtTime(selected.checked_in_at)}</div>
                <div><strong>Checked out:</strong> {fmtTime(selected.checked_out_at)}</div>
              </div>

              <div className="actions">
                {canCheckin && (
                  <button className="btn-primary" disabled={actionLoading} onClick={doCheckin}>
                    {actionLoading ? 'Processing…' : 'Check in'}
                  </button>
                )}
                {canCheckout && (
                  <button className="btn-primary" disabled={actionLoading} onClick={doCheckout}>
                    {actionLoading ? 'Processing…' : 'Check out'}
                  </button>
                )}
                {canAssign && availableRooms.length > 0 && (
                  <div className="assign-row">
                    <select value={roomChoice} onChange={(e) => setRoomChoice(e.target.value)}>
                      <option value="">Select room…</option>
                      {availableRooms.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.room_number} ({r.room_type}, {r.capacity}p)
                        </option>
                      ))}
                    </select>
                    <button disabled={!roomChoice || actionLoading} onClick={doAssign}>
                      {actionLoading ? 'Processing…' : 'Assign room'}
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'history' && (
        <div className="history-tab">
          {loading && history.length === 0 && <div className="state-loading">Loading…</div>}
          {!loading && history.length === 0 && <div className="state-empty">No reception activity yet.</div>}
          {history.length > 0 && (
            <table className="history-table">
              <thead><tr><th>Time</th><th>Event</th><th>Actor</th><th>Outcome</th></tr></thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id}>
                    <td>{fmtTime(h.created_at)}</td>
                    <td><span className="event-badge">{h.event_type}</span></td>
                    <td>{h.actor_user_id ?? '—'}</td>
                    <td>{h.outcome ?? '—'}</td>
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

export default Reception
