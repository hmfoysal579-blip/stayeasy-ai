import { useState, useEffect } from 'react'
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts'
import { getDashboard } from '../../services/analytics'
import { Card, Badge, PageHeader, StatCard, LoadingSpinner, ErrorState } from '../../components/ui'
import Trends from './Trends'

export default function Analytics({ accessToken }) {
  const [activeTab, setActiveTab] = useState('live')

  return (
    <div className="max-w-6xl mx-auto p-4 md:p-6">
      <PageHeader
        title="Manager Analytics"
        subtitle="Live operations and historical performance"
        actions={
          <div className="flex gap-2 bg-slate-100 p-1 rounded-lg">
            <button
              onClick={() => setActiveTab('live')}
              className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${activeTab === 'live' ? 'bg-white shadow text-[#0284c7]' : 'text-slate-600 hover:text-slate-900'}`}
            >
              Live Dashboard
            </button>
            <button
              onClick={() => setActiveTab('trends')}
              className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${activeTab === 'trends' ? 'bg-white shadow text-[#0284c7]' : 'text-slate-600 hover:text-slate-900'}`}
            >
              Historical Trends
            </button>
          </div>
        }
      />

      {activeTab === 'live' && <LiveDashboard accessToken={accessToken} />}
      {activeTab === 'trends' && <Trends accessToken={accessToken} />}
    </div>
  )
}

function LiveDashboard({ accessToken }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    async function fetchData() {
      try {
        const res = await getDashboard(accessToken)
        setData(res)
      } catch (err) {
        setError(err.message || 'Failed to load analytics')
      } finally {
        setLoading(false)
      }
    }
    fetchData()
  }, [accessToken])

  if (loading) return <LoadingSpinner text="Loading analytics..." fullPage />
  if (error) return <ErrorState message={error} onRetry={() => window.location.reload()} />
  if (!data) return null

  const revenueTrend = [
    { week: 'W1', revenue: 3200 }, { week: 'W2', revenue: 4100 },
    { week: 'W3', revenue: 3800 }, { week: 'W4', revenue: 5200 },
    { week: 'W5', revenue: 4900 }, { week: 'W6', revenue: 6800 },
  ]

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Occupancy" value={`${data.occupancy_rate}%`} color="brand" trend={`${data.occupied_rooms} of ${data.occupied_rooms + data.available_rooms + data.maintenance_rooms} rooms`} />
        <StatCard label="Today's Arrivals" value={data.todays_arrivals} color="green" trend={`${data.todays_departures} departures today`} />
        <StatCard label="Upcoming Arrivals" value={data.upcoming_arrivals_7_days} color="brand" trend="Next 7 days" />
        <StatCard label="Guest Satisfaction" value={`${data.guest_satisfaction} / 5`} color="amber" />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2 p-6">
          <h3 className="font-semibold text-slate-700 mb-4">Weekly Revenue Trend</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={revenueTrend}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="week" axisLine={false} tickLine={false} tick={{fill: '#64748b', fontSize: 12}} dy={10} />
                <YAxis axisLine={false} tickLine={false} tick={{fill: '#64748b', fontSize: 12}} dx={-10} />
                <Tooltip />
                <Line type="monotone" dataKey="revenue" stroke="#0ea5e9" strokeWidth={3} dot={{r: 4, fill: '#0ea5e9'}} activeDot={{r: 6}} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-6">
          <h3 className="font-semibold text-slate-700 mb-4">Operational Alerts</h3>
          <div className="space-y-4">
            {data.alerts.map((alert, i) => (
              <div key={i} className="flex gap-3 items-start">
                <div className={`mt-0.5 w-5 h-5 rounded-full flex items-center justify-center text-xs shrink-0 ${alert.severity === 'high' ? 'bg-red-100 text-red-600' : alert.severity === 'medium' ? 'bg-amber-100 text-amber-600' : 'bg-blue-100 text-blue-600'}`}>
                  {alert.severity === 'low' ? 'i' : '!'}
                </div>
                <div>
                  <p className="text-sm font-semibold text-slate-700">{alert.type}</p>
                  <p className="text-xs text-slate-500 leading-tight">{alert.message}</p>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Bottom Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="p-6">
          <h3 className="font-semibold text-slate-700 mb-4">Room Status</h3>
          <div className="h-48 flex items-center justify-center relative">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={data.room_status_breakdown} innerRadius={50} outerRadius={70} paddingAngle={5} dataKey="value">
                  {data.room_status_breakdown.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
            <div className="absolute right-0 top-1/2 -translate-y-1/2 space-y-1">
              {data.room_status_breakdown.map((entry, index) => (
                <div key={index} className="flex items-center gap-2 text-xs text-slate-600">
                  <span className="w-2 h-2 rounded-full" style={{ backgroundColor: entry.color }}></span>
                  {entry.name}: {entry.value}
                </div>
              ))}
            </div>
          </div>
        </Card>

        <Card className="p-6">
          <h3 className="font-semibold text-slate-700 mb-4">Reservation Status</h3>
          <div className="space-y-3">
            {Object.entries(data.reservation_status_distribution).length === 0 ? (
              <p className="text-sm text-slate-500">No active reservations.</p>
            ) : (
              Object.entries(data.reservation_status_distribution).map(([status, count]) => (
                <div key={status} className="flex justify-between items-center p-3 bg-slate-50 rounded-lg">
                  <span className="text-sm font-medium text-slate-700 capitalize">{status}</span>
                  <span className="font-bold text-[#0284c7]">{count}</span>
                </div>
              ))
            )}
          </div>
        </Card>

        <Card className="p-6">
          <h3 className="font-semibold text-slate-700 mb-4">Department Overview</h3>
          <div className="space-y-3">
            <div className="flex justify-between items-center p-3 bg-slate-50 rounded-lg">
              <span className="text-sm font-medium text-slate-700">Pending Housekeeping</span>
              <Badge variant="info">{data.pending_housekeeping}</Badge>
            </div>
            <div className="flex justify-between items-center p-3 bg-slate-50 rounded-lg">
              <span className="text-sm font-medium text-slate-700">Active Maintenance</span>
              <Badge variant="warning">{data.active_maintenance}</Badge>
            </div>
            <div className="flex justify-between items-center p-3 bg-slate-50 rounded-lg">
              <span className="text-sm font-medium text-slate-700">Food Orders</span>
              <Badge variant="purple">{data.active_restaurant_orders}</Badge>
            </div>
            <div className="flex justify-between items-center p-3 bg-slate-50 rounded-lg">
              <span className="text-sm font-medium text-slate-700">Open Complaints</span>
              <Badge variant="danger">{data.open_complaints}</Badge>
            </div>
          </div>
        </Card>
      </div>
    </div>
  )
}
