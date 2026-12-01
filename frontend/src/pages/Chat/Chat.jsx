import { useState, useRef, useEffect } from 'react'
import { authenticatedRequest } from '../../services/api'
import './Chat.css'

export default function Chat({ user, accessToken }) {
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: 'Hello! I am your StayEasy AI assistant. I can help with hotel policies, operations, and answering guest questions. How can I assist you today?',
      sources: null
    }
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [conversationId, setConversationId] = useState(null)
  const messagesEndRef = useRef(null)

  const suggestions = ['Maintenance', 'Housekeeping', 'Accounting', 'Eventing', 'Billing']

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages, loading])

  const handleSend = async (text) => {
    const messageText = text || input
    if (!messageText.trim() || loading) return

    // Optimistically add user message
    const newMessages = [...messages, { role: 'user', content: messageText }]
    setMessages(newMessages)
    setInput('')
    setLoading(true)

    try {
      const payload = {
        message: messageText,
        ...(conversationId ? { conversation_id: conversationId } : {})
      }
      
      const data = await authenticatedRequest('/api/chat', accessToken, {
        method: 'POST',
        body: JSON.stringify(payload)
      })

      if (data.conversation_id) setConversationId(data.conversation_id)

      // Build AI message
      const aiMessage = {
        role: 'assistant',
        content: data.response,
        sources: data.sources && data.sources.length > 0 ? data.sources : null
      }
      
      // If there is a pending confirmation, we can show a notice
      if (data.pending_confirmations && data.pending_confirmations.length > 0) {
        aiMessage.pending_confirmation = data.pending_confirmations[0]
      }

      setMessages((prev) => [...prev, aiMessage])
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: 'I apologize, but I encountered an error. Please try again later.', isError: true }
      ])
    } finally {
      setLoading(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="flex flex-col h-[calc(100vh-4rem)] bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
      {/* Header */}
      <div className="bg-slate-800 text-white px-6 py-4 flex items-center gap-3">
        <div className="w-8 h-8 rounded bg-brand flex items-center justify-center text-lg font-bold">S</div>
        <div>
          <h2 className="font-semibold text-lg leading-tight">StayEasy AI | RAG</h2>
          <p className="text-xs text-slate-400">Connected to Hotel Database</p>
        </div>
      </div>

      {/* Chat Area */}
      <div className="flex-1 overflow-y-auto p-6 chat-scroll bg-slate-50">
        <div className="max-w-4xl mx-auto space-y-6">
          {messages.map((msg, index) => (
            <div key={index} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              
              {/* Avatar */}
              {msg.role === 'assistant' && (
                <div className="w-8 h-8 rounded bg-brand text-white flex items-center justify-center text-sm font-bold mr-3 shrink-0">
                  AI
                </div>
              )}

              {/* Message Bubble */}
              <div className={`max-w-[80%] rounded-2xl px-5 py-3 shadow-sm ${
                msg.role === 'user' 
                  ? 'bg-brand text-white rounded-br-none' 
                  : 'bg-white text-slate-700 border border-slate-200 rounded-bl-none'
              } ${msg.isError ? 'bg-red-50 border-red-200 text-red-600' : ''}`}>
                
                <div className="whitespace-pre-wrap text-[15px] leading-relaxed">
                  {msg.content}
                </div>

                {/* Sources Tag */}
                {msg.sources && (
                  <div className="mt-3 pt-3 border-t border-slate-100 flex items-center gap-2">
                    <span className="text-xs text-slate-400 bg-slate-100 px-2 py-1 rounded">
                      📚 RAG Sources: {msg.sources.map(s => s.filename).join(', ')}
                    </span>
                  </div>
                )}

                {/* Pending Confirmation Warning */}
                {msg.pending_confirmation && (
                  <div className="mt-3 p-3 bg-amber-50 border border-amber-200 rounded-lg text-sm text-amber-800">
                    <strong>Action Required:</strong> {msg.pending_confirmation.summary.title}. 
                    Please go to the <a href="#" onClick={(e) => { e.preventDefault(); window.location.reload(); }} className="underline font-semibold">Confirmations</a> tab to approve.
                  </div>
                )}
              </div>

              {/* User Avatar */}
              {msg.role === 'user' && (
                <div className="w-8 h-8 rounded bg-slate-300 text-slate-600 flex items-center justify-center text-sm font-bold ml-3 shrink-0">
                  {user?.username?.charAt(0).toUpperCase() || 'U'}
                </div>
              )}
            </div>
          ))}

          {loading && (
            <div className="flex justify-start">
              <div className="w-8 h-8 rounded bg-brand text-white flex items-center justify-center text-sm font-bold mr-3 shrink-0">AI</div>
              <div className="bg-white border border-slate-200 rounded-2xl rounded-bl-none px-5 py-4 shadow-sm flex gap-1 items-center">
                <div className="w-2 h-2 bg-slate-400 rounded-full dot-typing"></div>
                <div className="w-2 h-2 bg-slate-400 rounded-full dot-typing"></div>
                <div className="w-2 h-2 bg-slate-400 rounded-full dot-typing"></div>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Input Area */}
      <div className="bg-white border-t border-slate-200 p-4">
        <div className="max-w-4xl mx-auto">
          {/* Suggestion Chips */}
          <div className="flex gap-2 mb-3 overflow-x-auto pb-1">
            {suggestions.map(s => (
              <button 
                key={s} 
                onClick={() => handleSend(s)}
                className="text-xs bg-slate-100 hover:bg-slate-200 text-slate-600 px-3 py-1.5 rounded-full border border-slate-200 transition-colors whitespace-nowrap"
              >
                {s}
              </button>
            ))}
          </div>

          {/* Input Box */}
          <div className="relative flex items-center">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask a question or request a department action..."
              className="w-full pl-4 pr-12 py-3 bg-slate-50 border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand focus:border-transparent text-sm"
            />
            <button
              onClick={() => handleSend()}
              disabled={!input.trim() || loading}
              className="absolute right-2 p-2 bg-brand text-white rounded-lg hover:bg-brand-dark disabled:opacity-50 transition-colors"
            >
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5">
                <path d="M3.478 2.404a.75.75 0 00-.926.941l2.432 7.905H13.5a.75.75 0 010 1.5H4.984l-2.432 7.905a.75.75 0 00.926.94 60.519 60.519 0 0018.445-8.986.75.75 0 000-1.218A60.517 60.517 0 003.478 2.404z" />
              </svg>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
