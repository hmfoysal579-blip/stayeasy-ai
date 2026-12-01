import { useState, useEffect } from 'react'
import { LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts'
import { getTrends } from '../../services/analytics'

function fmtDate(d) {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export default function Trends({ accessToken }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const today = new Date()
  const lastWeek = new Date()
  lastWeek.setDate(today.getDate() - 7)

  const [startDate, setStartDate] = useState(fmtDate(lastWeek))
  const [endDate, setEndDate] = useState(fmtDate(today))

  const loadData = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await getTrends(accessToken, startDate, endDate)
      setData(res)
    } catch (err) {
      setError(err.message || 'Failed to load trends')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  const setQuickRange = (days) => {
    const end = new Date()
    const start = new Date()
    start.setDate(end.getDate() - days)
    setStartDate(fmtDate(start))
    setEndDate(fmtDate(end))
  }

  const totalReservations = data?.reservations.reduce((sum, r) => sum + r.created, 0) || 0
  const avgOccupancy = data?.occupancy.length > 0
    ? Math.round(data.occupancy.reduce((sum, o) => sum + o.occupancy_rate, 0) / data.occupancy.length)
    : 0

  const combinedTasks = data?.housekeeping.map((hk, i) => ({
    date: hk.date,
    hk_completed: hk.completed,
    maint_completed: data.maintenance[i]?.completed || 0,
  })) || []

  return (
    <div className="space-y-6">
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm flex flex-wrap gap-4 items-end">
        <div>
          <label className="block text-xs font-semibold text-slate-500 mb-1">Start Date</label>
          <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-500 mb-1">End Date</label>
          <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        </div>
        <button onClick={loadData} disabled={loading} className="bg-brand text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-brand-dark disabled:opacity-50">
          {loading ? 'Loading...' : 'Apply Filter'}
        </button>
        <div className="flex gap-2 ml-auto">
          <button onClick={() => setQuickRange(7)} className="text-xs bg-slate-100 hover:bg-slate-200 px-3 py-1.5 rounded">Last 7d</button>
          <button onClick={() => setQuickRange(30)} className="text-xs bg-slate-100 hover:bg-slate-200 px-3 py-1.5 rounded">Last 30d</button>
        </div>
      </div>

      {error && <div className="p-4 bg-red-50 text-red-700 rounded-lg border border-red-200">{error}</div>}

      {loading && !data && <div className="p-8 text-center text-slate-500">Loading trends...</div>}

      {data && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
              <p className="text-xs font-semibold text-slate-500 uppercase mb-1">Reporting Period</p>
              <h3 className="text-xl font-bold text-slate-800">{data.days} Days</h3>
              <p className="text-xs text-slate-500 mt-1">{data.period_start} to {data.period_end}</p>
            </div>
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
              <p className="text-xs font-semibold text-slate-500 uppercase mb-1">Average Occupancy</p>
              <h3 className="text-2xl font-bold text-brand">{avgOccupancy}%</h3>
            </div>
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
              <p className="text-xs font-semibold text-slate-500 uppercase mb-1">New Reservations</p>
              <h3 className="text-2xl font-bold text-slate-800">{totalReservations}</h3>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
              <h3 className="font-semibold text-slate-700 mb-4">Occupancy Trend</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.occupancy}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 11 }} dy={10} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 11 }} dx={-10} domain={[0, 100]} />
                    <Tooltip />
                    <Line type="monotone" dataKey="occupancy_rate" name="Occupancy %" stroke="#0ea5e9" strokeWidth={3} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
              <h3 className="font-semibold text-slate-700 mb-4">Reservation Activity</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.reservations}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 11 }} dy={10} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 11 }} dx={-10} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="checked_in" name="Check-ins" fill="#22c55e" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="checked_out" name="Check-outs" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
              <h3 className="font-semibold text-slate-700 mb-4">Task Completions</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={combinedTasks}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 11 }} dy={10} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 11 }} dx={-10} />
                    <Tooltip />
                    <Legend />
                    <Line type="monotone" dataKey="hk_completed" name="Housekeeping" stroke="#8b5cf6" strokeWidth={2} />
                    <Line type="monotone" dataKey="maint_completed" name="Maintenance" stroke="#ef4444" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
              <h3 className="font-semibold text-slate-700 mb-4">Guest Feedback & Complaints</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.guest_experience}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 11 }} dy={10} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 11 }} dx={-10} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="feedback" name="Feedback" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="complaints" name="Complaints" fill="#ef4444" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
