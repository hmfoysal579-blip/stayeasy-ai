import { useState, useEffect, useCallback } from 'react'
import { getAuditStats, listAuditLogs, getAuditLog } from '../../services/audit'
import { Card, Button, Badge, PageHeader, StatCard, LoadingSpinner, ErrorState, EmptyState } from '../../components/ui'
import './Audit.css'

const PAGE_SIZE = 25

const ACTION_OPTIONS = [
  { value: '', label: 'All Actions' },
  { value: 'create', label: 'Create' },
  { value: 'update', label: 'Update' },
  { value: 'cancel', label: 'Cancel / Reject' },
  { value: 'complete', label: 'Complete' },
  { value: 'fail', label: 'Fail' },
]
const RESOURCE_OPTIONS = [
  { value: '', label: 'All Resources' },
  { value: 'reservation', label: 'Reservation' },
  { value: 'housekeeping_task', label: 'Housekeeping Task' },
  { value: 'maintenance_task', label: 'Maintenance Task' },
  { value: 'confirmation', label: 'AI Confirmation' },
]
const OUTCOME_OPTIONS = [
  { value: '', label: 'All Outcomes' },
  { value: 'pending', label: 'Pending' },
  { value: 'approved', label: 'Approved' },
  { value: 'rejected', label: 'Rejected' },
  { value: 'executed', label: 'Executed' },
  { value: 'completed', label: 'Completed' },
  { value: 'failed', label: 'Failed' },
  { value: 'expired', label: 'Expired' },
]

function fmtDate(d) {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function fmtTime(iso) {
  if (!iso) return '—'
  try { return new Date(iso).toLocaleString() } catch { return iso }
}

function eventBadgeVariant(eventType) {
  if (eventType.endsWith('.executed') || eventType.endsWith('_completed') || eventType.endsWith('.checked_out')) return 'success'
  if (eventType.endsWith('.approved') || eventType.endsWith('.checked_in')) return 'info'
  if (eventType.endsWith('.rejected') || eventType.endsWith('.failed')) return 'danger'
  if (eventType.endsWith('.expired')) return 'default'
  if (eventType.endsWith('.created') || eventType.endsWith('_created')) return 'warning'
  return 'default'
}

export default function Audit({ accessToken, onNavigate }) {
  const [items, setItems] = useState([])
  const [count, setCount] = useState(0)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [stats, setStats] = useState(null)
  const [selected, setSelected] = useState(null)

  const [action, setAction] = useState('')
  const [resourceType, setResourceType] = useState('')
  const [outcome, setOutcome] = useState('')
  const [actorId, setActorId] = useState('')
  const [search, setSearch] = useState('')
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')

  const loadStats = useCallback(async () => {
    try { setStats(await getAuditStats(accessToken)) } catch (e) { /* silent */ }
  }, [accessToken])

  const load = useCallback(async () => {
    setLoading(true); setError(null)
    try {
      const params = { limit: PAGE_SIZE, offset }
      if (action) params.action = action
      if (resourceType) params.resource_type = resourceType
      if (outcome) params.outcome = outcome
      if (actorId) params.actor_user_id = parseInt(actorId, 10)
      if (search) params.q = search
      if (since) params.since = new Date(since + 'T00:00:00').toISOString()
      if (until) params.until = new Date(until + 'T23:59:59').toISOString()
      const data = await listAuditLogs(accessToken, params)
      setItems(data.items || [])
      setCount(data.count || 0)
    } catch (e) {
      setError(e.message || 'Failed to load audit logs')
    } finally {
      setLoading(false)
    }
  }, [accessToken, offset, action, resourceType, outcome, actorId, search, since, until])

  useEffect(() => { loadStats() }, [loadStats])
  useEffect(() => { load() }, [load])

  const applyFilter = () => { setOffset(0); load() }

  const resetFilters = () => {
    setAction(''); setResourceType(''); setOutcome('')
    setActorId(''); setSearch(''); setSince(''); setUntil('')
    setOffset(0)
  }

  const applyDatePreset = (days) => {
    const end = new Date()
    const start = new Date()
    start.setDate(end.getDate() - days)
    setSince(fmtDate(start)); setUntil(fmtDate(end)); setOffset(0)
  }

  const openDetail = async (id) => {
    try { setSelected(await getAuditLog(accessToken, id)) }
    catch (e) { setError(e.message || 'Failed to load record') }
  }

  const totalPages = Math.max(1, Math.ceil(count / PAGE_SIZE))
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1

  return (
    <div className="max-w-6xl mx-auto p-4 md:p-6">
      <PageHeader
        title="Admin Audit"
        subtitle="Read-only inspection of all recorded operational events"
        actions={onNavigate && <Button variant="secondary" size="sm" onClick={() => onNavigate('dashboard')}>← Back to Dashboard</Button>}
      />

      {stats && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
          <StatCard label="Total Records" value={stats.total} color="brand" />
          <StatCard label="Last 24 hours" value={stats.last_24h} color="brand" />
          <StatCard label="Last 7 days" value={stats.last_7_days} color="green" />
          <StatCard label="Distinct Actors" value={stats.distinct_actors} color="purple" />
        </div>
      )}

      <Card className="p-5 mb-6">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 mb-3">
          <div className="flex flex-col gap-1">
            <label className="text-xs font-semibold text-slate-500 uppercase">Action</label>
            <select value={action} onChange={(e) => setAction(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0284c7]">
              {ACTION_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-semibold text-slate-500 uppercase">Resource</label>
            <select value={resourceType} onChange={(e) => setResourceType(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0284c7]">
              {RESOURCE_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-semibold text-slate-500 uppercase">Outcome</label>
            <select value={outcome} onChange={(e) => setOutcome(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0284c7]">
              {OUTCOME_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-semibold text-slate-500 uppercase">Actor ID</label>
            <input type="number" placeholder="e.g. 9" min="1" value={actorId} onChange={(e) => setActorId(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0284c7]" />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-3">
          <div className="flex flex-col gap-1 md:col-span-1">
            <label className="text-xs font-semibold text-slate-500 uppercase">Search</label>
            <input type="text" placeholder="event / resource / metadata" value={search} onChange={(e) => setSearch(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0284c7]" />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-semibold text-slate-500 uppercase">Since</label>
            <input type="date" value={since} onChange={(e) => setSince(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0284c7]" />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-semibold text-slate-500 uppercase">Until</label>
            <input type="date" value={until} onChange={(e) => setUntil(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0284c7]" />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100">
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => applyDatePreset(0)}>Today</Button>
            <Button variant="secondary" size="sm" onClick={() => applyDatePreset(7)}>Last 7d</Button>
            <Button variant="secondary" size="sm" onClick={() => applyDatePreset(30)}>Last 30d</Button>
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" size="sm" onClick={resetFilters}>Reset</Button>
            <Button variant="primary" size="sm" onClick={applyFilter} disabled={loading}>
              {loading ? 'Loading…' : 'Apply Filters'}
            </Button>
          </div>
        </div>
      </Card>

      {error && <div className="mb-4"><ErrorState message={error} onRetry={load} /></div>}

      <Card>
        {loading && items.length === 0 && <LoadingSpinner text="Loading records..." />}
        {!loading && items.length === 0 && !error && <EmptyState title="No records found" description="No audit records match the current filters." />}
        {items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">Timestamp</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">Event</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">Actor</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">Resource</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">Outcome</th>
                  <th className="px-4 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50 transition-colors">
                    <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">{fmtTime(row.created_at)}</td>
                    <td className="px-4 py-3"><Badge variant={eventBadgeVariant(row.event_type)}>{row.event_type}</Badge></td>
                    <td className="px-4 py-3 text-slate-700">{row.actor_user_id ?? '—'}</td>
                    <td className="px-4 py-3 text-xs font-mono text-slate-600">
                      {row.resource_type ? `${row.resource_type}${row.resource_ref ? ` #${row.resource_ref}` : ''}` : '—'}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{row.outcome ?? '—'}</td>
                    <td className="px-4 py-3 text-right">
                      <Button variant="primary" size="sm" onClick={() => openDetail(row.id)}>View</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {count > 0 && (
        <div className="flex items-center justify-center gap-4 mt-4 text-sm text-slate-600">
          <Button variant="secondary" size="sm" disabled={currentPage <= 1 || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>← Prev</Button>
          <span>Page {currentPage} of {totalPages} · {count} records</span>
          <Button variant="secondary" size="sm" disabled={currentPage >= totalPages || loading} onClick={() => setOffset(offset + PAGE_SIZE)}>Next →</Button>
        </div>
      )}

      {selected && (
        <div className="fixed inset-0 bg-slate-900/50 flex items-center justify-center z-50 p-4" onClick={() => setSelected(null)}>
          <div className="bg-white rounded-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto p-6" onClick={(e) => e.stopPropagation()}>
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold text-slate-800">Audit Record #{selected.id}</h2>
              <button className="text-slate-400 hover:text-slate-700 text-xl" onClick={() => setSelected(null)}>✕</button>
            </div>
            <table className="w-full text-sm mb-4">
              <tbody className="divide-y divide-slate-100">
                <tr><td className="py-2 text-slate-500 font-semibold w-1/3">Timestamp</td><td className="py-2">{fmtTime(selected.created_at)}</td></tr>
                <tr><td className="py-2 text-slate-500 font-semibold">Event</td><td className="py-2"><Badge variant={eventBadgeVariant(selected.event_type)}>{selected.event_type}</Badge></td></tr>
                <tr><td className="py-2 text-slate-500 font-semibold">Actor</td><td className="py-2">{selected.actor_user_id ?? '—'}</td></tr>
                <tr><td className="py-2 text-slate-500 font-semibold">Hotel ID</td><td className="py-2">{selected.hotel_id ?? '—'}</td></tr>
                <tr><td className="py-2 text-slate-500 font-semibold">Tool</td><td className="py-2">{selected.tool_name ?? '—'}</td></tr>
                <tr><td className="py-2 text-slate-500 font-semibold">Resource</td><td className="py-2">{selected.resource_type ?? '—'}{selected.resource_ref ? ` #${selected.resource_ref}` : ''}</td></tr>
                <tr><td className="py-2 text-slate-500 font-semibold">Confirmation</td><td className="py-2">{selected.confirmation_id ?? '—'}</td></tr>
                <tr><td className="py-2 text-slate-500 font-semibold">Outcome</td><td className="py-2">{selected.outcome ?? '—'}</td></tr>
              </tbody>
            </table>
            {selected.metadata_json && (
              <>
                <h3 className="text-xs font-semibold text-slate-500 uppercase mb-2">Metadata</h3>
                <pre className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-xs whitespace-pre-wrap break-all max-h-48 overflow-y-auto">{selected.metadata_json}</pre>
              </>
            )}
            <p className="text-xs text-slate-400 italic mt-4 pt-3 border-t border-slate-100">Read-only. Audit records cannot be edited or deleted.</p>
          </div>
        </div>
      )}
    </div>
  )
}
