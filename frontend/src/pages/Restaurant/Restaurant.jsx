import { useState, useEffect, useCallback } from 'react'
import { listOrders, updateOrderStatus, getMenuItems } from '../../services/restaurant'
import { hasPermission } from '../../utils/permissions'
import { LoadingSpinner, ErrorState, EmptyState } from '../../components/ui'

function fmtTime(iso) { if (!iso) return '—'; try { return new Date(iso).toLocaleString() } catch { return iso } }

export default function Restaurant({ user, accessToken }) {
  const canUpdate = hasPermission(user?.role, 'restaurant.update');
  const [tab, setTab] = useState('orders')
  const [orders, setOrders] = useState([])
  const [menu, setMenu] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [statusFilter, setStatusFilter] = useState('')

  const loadOrders = useCallback(async () => {
    setLoading(true); setError(null)
    try { setOrders(await listOrders(accessToken, statusFilter) || []) } 
    catch (e) { setError(e.message) } 
    finally { setLoading(false) }
  }, [accessToken, statusFilter])

  const loadMenu = useCallback(async () => {
    setLoading(true); setError(null)
    try { setMenu(await getMenuItems(accessToken) || []) } 
    catch (e) { setError(e.message) } 
    finally { setLoading(false) }
  }, [accessToken])

  useEffect(() => {
    if (tab === 'orders') loadOrders()
    else if (tab === 'menu') loadMenu()
  }, [tab, loadOrders, loadMenu])

  const handleStatusChange = async (id, newStatus) => {
    try {
      await updateOrderStatus(accessToken, id, newStatus)
      loadOrders()
    } catch (e) { alert(e.message) }
  }

  const getStatusColor = (status) => {
    switch(status) {
      case 'new': return 'bg-blue-100 text-blue-700'
      case 'confirmed': return 'bg-indigo-100 text-indigo-700'
      case 'preparing': return 'bg-amber-100 text-amber-700'
      case 'ready': return 'bg-purple-100 text-purple-700'
      case 'delivered': return 'bg-green-100 text-green-700'
      case 'cancelled': return 'bg-red-100 text-red-700'
      default: return 'bg-slate-100 text-slate-700'
    }
  }

  const getNextStatus = (current) => {
    const flow = { 'new': 'confirmed', 'confirmed': 'preparing', 'preparing': 'ready', 'ready': 'delivered' }
    return flow[current]
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between border-b pb-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Room Service & Kitchen</h1>
          <p className="text-slate-500 text-sm mt-1">Manage food orders and restaurant menu</p>
        </div>
        <div className="flex gap-2 bg-slate-100 p-1 rounded-lg">
          <button onClick={() => setTab('orders')} className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${tab === 'orders' ? 'bg-white shadow text-brand' : 'text-slate-600 hover:text-slate-900'}`}>Orders</button>
          <button onClick={() => setTab('menu')} className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${tab === 'menu' ? 'bg-white shadow text-brand' : 'text-slate-600 hover:text-slate-900'}`}>Menu Items</button>
        </div>
      </div>

      {error && <ErrorState message={error} />}

      {tab === 'orders' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex justify-between items-center bg-slate-50">
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white">
              <option value="">All Active Orders</option>
              <option value="new">New (Awaiting Confirm)</option>
              <option value="confirmed">Confirmed</option>
              <option value="preparing">Preparing</option>
              <option value="ready">Ready for Delivery</option>
              <option value="delivered">Delivered</option>
            </select>
            <button onClick={loadOrders} className="text-sm text-brand font-medium hover:underline">Refresh</button>
          </div>

          <div className="divide-y divide-slate-100">
            {orders.length === 0 && !loading && <EmptyState title="No orders" description="There are no active food orders." />}
            {orders.map(order => (
              <div key={order.id} className="p-4 hover:bg-slate-50">
                <div className="flex justify-between items-start mb-2">
                  <div className="flex items-center gap-3">
                    <h3 className="font-bold text-lg text-slate-800">Order #{order.id}</h3>
                    <span className="font-semibold text-sm bg-slate-200 text-slate-700 px-2 py-0.5 rounded">Room {order.room_id}</span>
                    <span className={`text-xs px-2 py-1 rounded font-bold uppercase tracking-wider ${getStatusColor(order.status)}`}>{order.status}</span>
                  </div>
                  <span className="text-sm text-slate-500">{fmtTime(order.created_at)}</span>
                </div>
                
                <ul className="text-sm text-slate-600 mb-3 ml-2 list-disc">
                  {order.items.map(item => (
                    <li key={item.id}><strong>{item.quantity}x</strong> {item.item_name} (${item.price_at_order})</li>
                  ))}
                </ul>
                
                {order.notes && (
                  <div className="mb-3 p-2 bg-amber-50 border border-amber-200 rounded text-sm text-amber-800">
                    <strong>Note:</strong> {order.notes}
                  </div>
                )}

                <div className="flex justify-between items-center mt-3 pt-3 border-t border-slate-100">
                  <span className="font-bold text-slate-800">Total: ${order.total_amount}</span>
                  
                  <div className="flex gap-2">
                    {canUpdate && order.status !== 'delivered' && order.status !== 'cancelled' && (
                      <>
                        <button onClick={() => handleStatusChange(order.id, 'cancelled')} className="px-3 py-1.5 text-sm text-red-600 border border-red-200 rounded hover:bg-red-50 transition-colors">Cancel</button>
                        <button onClick={() => handleStatusChange(order.id, getNextStatus(order.status))} className="px-4 py-1.5 text-sm font-medium bg-brand text-white rounded hover:bg-brand-dark transition-colors">
                          Mark as {getNextStatus(order.status).toUpperCase()}
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'menu' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold">
              <tr><th className="px-6 py-3">Item Name</th><th className="px-6 py-3">Category</th><th className="px-6 py-3">Price</th><th className="px-6 py-3">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {menu.map(item => (
                <tr key={item.id}>
                  <td className="px-6 py-4 font-medium text-slate-800">{item.name}</td>
                  <td className="px-6 py-4 capitalize">{item.category}</td>
                  <td className="px-6 py-4">${item.price}</td>
                  <td className="px-6 py-4">
                    <span className={`px-2 py-1 rounded text-xs font-semibold ${item.is_available ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                      {item.is_available ? 'AVAILABLE' : 'OUT OF STOCK'}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
