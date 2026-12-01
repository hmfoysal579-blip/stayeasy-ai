import { useState, useEffect } from 'react'
import { createRequest, listRequests } from '../../services/guestRequests'
import { getMenuItems, createOrder } from '../../services/restaurant'

export default function GuestPortal({ accessToken }) {
  const [activeTab, setActiveTab] = useState('My Stay')
  const [chatOpen, setChatOpen] = useState(false)
  
  // Ticketing State
  const [requests, setRequests] = useState([])
  const [department, setDepartment] = useState('housekeeping')
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(false)

  // Restaurant State
  const [menuItems, setMenuItems] = useState([])
  const [cart, setCart] = useState({}) // { menuItemId: quantity }

  const roomId = 1 

  const fetchRequests = async () => {
    try {
      const data = await listRequests(accessToken)
      setRequests(data.filter(r => r.room_id === roomId))
    } catch (err) { console.error(err) }
  }

  const fetchMenu = async () => {
    try {
      const data = await getMenuItems(accessToken)
      setMenuItems(data || [])
    } catch (err) { console.error(err) }
  }

  useEffect(() => {
    if (accessToken) {
      fetchRequests()
      fetchMenu()
    }
  }, [accessToken])

  const handleSendRequest = async (e) => {
    e.preventDefault()
    if (!message.trim()) return
    setLoading(true)
    try {
      await createRequest(accessToken, { room_id: roomId, department, message })
      setMessage('')
      fetchRequests()
    } catch (err) {
      alert("Failed to send request: " + err.message)
    } finally {
      setLoading(false)
    }
  }

  const handlePlaceOrder = async () => {
    const items = Object.keys(cart).filter(id => cart[id] > 0).map(id => ({
      menu_item_id: parseInt(id),
      quantity: cart[id]
    }))
    
    if (items.length === 0) return alert("Your cart is empty")
    
    setLoading(true)
    try {
      await createOrder(accessToken, { room_id: roomId, items })
      setCart({})
      alert("Order placed successfully! The kitchen is preparing it.")
    } catch (err) {
      alert("Failed to place order: " + err.message)
    } finally {
      setLoading(false)
    }
  }

  const updateCart = (id, delta) => {
    setCart(prev => {
      const current = prev[id] || 0
      const next = Math.max(0, current + delta)
      return { ...prev, [id]: next }
    })
  }

  const totalAmount = Object.keys(cart).reduce((sum, id) => {
    const item = menuItems.find(m => m.id === parseInt(id))
    return sum + (item ? item.price * cart[id] : 0)
  }, 0)

  return (
    <div className="min-h-screen bg-slate-100 flex justify-center font-sans text-slate-800">
      <div className="w-full max-w-md bg-white shadow-2xl relative flex flex-col h-screen overflow-hidden border-x border-slate-200">
        
        {/* Header */}
        <div className="bg-[#0f172a] text-white px-6 py-6 pb-8 rounded-b-3xl shadow-md relative overflow-hidden shrink-0">
          <div className="absolute top-0 right-0 w-32 h-32 bg-white/5 rounded-full -mr-10 -mt-10"></div>
          <div className="flex justify-between items-center mb-6 relative z-10">
            <div className="flex items-center gap-2 text-sm font-medium">
              <span className="text-xl">🏨</span> StayEasy.ai
            </div>
          </div>
          <div className="relative z-10">
            <h1 className="text-2xl font-bold">Welcome back, Alex!</h1>
            <p className="text-slate-400 text-sm mt-1">Room {roomId}</p>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex justify-around border-b border-slate-200 px-2 pt-2 shrink-0">
          {['My Stay', 'Dining', 'Services'].map(tab => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`pb-3 px-2 text-sm font-semibold transition-colors border-b-2 ${
                activeTab === tab 
                  ? 'border-[#0284c7] text-[#0284c7]' 
                  : 'border-transparent text-slate-500 hover:text-slate-700'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>

        {/* Main Content Area */}
        <div className="flex-1 overflow-y-auto p-5 space-y-6">
          
          {/* MY STAY TAB */}
          {activeTab === 'My Stay' && (
            <>
              <div className="bg-white border border-slate-200 p-4 rounded-xl shadow-sm">
                <h3 className="font-bold text-slate-800 mb-3 text-sm">Request a Service</h3>
                <form onSubmit={handleSendRequest} className="space-y-3">
                  <select value={department} onChange={e => setDepartment(e.target.value)} className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#0284c7]">
                    <option value="housekeeping">🧹 Housekeeping</option>
                    <option value="maintenance">🔧 Maintenance</option>
                  </select>
                  <textarea value={message} onChange={e => setMessage(e.target.value)} placeholder="How can we help you?" className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-sm h-20 resize-none focus:outline-none focus:ring-2 focus:ring-[#0284c7]" required />
                  <button type="submit" disabled={loading} className="w-full bg-[#0284c7] text-white font-semibold py-2 rounded-lg text-sm hover:bg-[#0369a1] transition-colors">
                    {loading ? 'Sending...' : 'Send Request'}
                  </button>
                </form>
              </div>

              <div>
                <h3 className="font-bold text-slate-800 mb-3 text-sm">My Requests</h3>
                {requests.length === 0 ? <p className="text-xs text-slate-500">No requests yet.</p> : (
                  <div className="space-y-3">
                    {requests.map(req => (
                      <div key={req.id} className="bg-white border border-slate-200 p-3 rounded-xl shadow-sm">
                        <div className="flex justify-between items-center mb-2">
                          <span className="text-xs font-bold uppercase text-[#0284c7]">{req.department}</span>
                          <span className={`text-[10px] px-2 py-0.5 rounded font-semibold ${req.status === 'resolved' ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'}`}>{req.status}</span>
                        </div>
                        <p className="text-sm text-slate-700">{req.message}</p>
                        {req.reply_message && (
                          <div className="mt-2 pt-2 border-t border-slate-100 bg-slate-50 p-2 rounded">
                            <p className="text-xs text-slate-500 font-semibold mb-1">Reply:</p>
                            <p className="text-sm text-slate-800">{req.reply_message}</p>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}

          {/* DINING TAB */}
          {activeTab === 'Dining' && (
            <div className="space-y-4">
              <h3 className="font-bold text-slate-800 text-sm">Restaurant Menu</h3>
              <div className="space-y-3">
                {menuItems.map(item => (
                  <div key={item.id} className="bg-white border border-slate-200 p-3 rounded-xl shadow-sm flex justify-between items-center">
                    <div>
                      <p className="font-semibold text-slate-800 text-sm">{item.name}</p>
                      <p className="text-xs text-slate-500">${item.price}</p>
                    </div>
                    <div className="flex items-center gap-3 bg-slate-50 rounded-lg p-1 border border-slate-200">
                      <button onClick={() => updateCart(item.id, -1)} className="w-6 h-6 flex items-center justify-center rounded bg-white border border-slate-300 font-bold text-slate-600 hover:bg-slate-100">-</button>
                      <span className="w-4 text-center text-sm font-semibold">{cart[item.id] || 0}</span>
                      <button onClick={() => updateCart(item.id, 1)} className="w-6 h-6 flex items-center justify-center rounded bg-white border border-slate-300 font-bold text-slate-600 hover:bg-slate-100">+</button>
                    </div>
                  </div>
                ))}
              </div>

              {totalAmount > 0 && (
                <div className="bg-slate-50 border border-slate-200 p-4 rounded-xl mt-4">
                  <div className="flex justify-between items-center mb-3">
                    <span className="font-semibold text-slate-700">Total:</span>
                    <span className="font-bold text-lg text-slate-800">${totalAmount.toFixed(2)}</span>
                  </div>
                  <button onClick={handlePlaceOrder} disabled={loading} className="w-full bg-[#0284c7] text-white font-semibold py-2 rounded-lg text-sm hover:bg-[#0369a1] transition-colors">
                    {loading ? 'Placing Order...' : 'Place Order'}
                  </button>
                </div>
              )}
            </div>
          )}

        </div>

        {/* Floating Chat Widget */}
        {chatOpen && (
          <div className="absolute bottom-4 right-4 left-4 bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col h-80 z-50">
            <div className="bg-[#0f172a] text-white px-4 py-3 rounded-t-2xl flex justify-between items-center">
              <div className="flex items-center gap-2">
                <div className="w-6 h-6 bg-[#0284c7] rounded-full flex items-center justify-center text-xs">AI</div>
                <span className="font-semibold text-sm">Chat Support</span>
              </div>
              <button onClick={() => setChatOpen(false)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="flex-1 bg-slate-50 p-4 overflow-y-auto">
              <div className="bg-white border border-slate-200 p-3 rounded-2xl rounded-bl-none shadow-sm w-[85%] text-sm text-slate-700">
                Hey Alex! How can I help you today?
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
