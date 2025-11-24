import { useState } from 'react'
import './App.css'

function App() {
  const [isChatOpen, setIsChatOpen] = useState(false)
  const [messages, setMessages] = useState([])
  const [inputMessage, setInputMessage] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  // Backend URL: can be overridden by Vite env var VITE_API_URL
  const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

  const toggleChat = () => {
    setIsChatOpen(!isChatOpen)
  }

  const sendMessage = async () => {
    if (!inputMessage.trim()) return

    const userMessage = { text: inputMessage, sender: 'user' }
    setMessages([...messages, userMessage])
    setInputMessage('')
    setIsLoading(true)

    try {
      const response = await fetch(`${API_URL}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: inputMessage }),
      })

      const data = await response.json()
      // backend returns { answer: string, sources: [...] }
      const botText = data.answer || 'Sorry, I could not process that.'
      const botMessage = { text: botText, sender: 'bot' }
      setMessages(prev => [...prev, botMessage])
    } catch (error) {
      const errorMessage = { text: 'API unavailable. Please check the backend.', sender: 'bot' }
      setMessages(prev => [...prev, errorMessage])
    } finally {
      setIsLoading(false)
    }
  }

  const handleKeyPress = (e) => {
    if (e.key === 'Enter') sendMessage()
  }

  return (
    <div className="antialiased">
      <div className="chat-launcher" onClick={toggleChat}>
        <div className="avatar-wrap">
          <img src="/src/assets/robot-removebg-preview.png" className="launcher-avatar" />
        </div>
      </div>

      {isChatOpen && (
        <div className="chatbox">
          <div className="chatbox-header">
            <h3>Chat Assistant</h3>
            <button className="chatbox-close" onClick={toggleChat}>×</button>
          </div>

          <div className="chatbox-body">
            {messages.length === 0 && (
              <div className="welcome-message">Hi! How can I help you today?</div>
            )}

            {messages.map((msg, index) => (
              <div key={index} className={`chat-message ${msg.sender}`}>
                <div className="chat-bubble">{msg.text}</div>
              </div>
            ))}

            {isLoading && (
              <div className="chat-message bot">
                <div className="chat-bubble loading">
                  <span>.</span><span>.</span><span>.</span>
                </div>
              </div>
            )}
          </div>

          <div className="chatbox-input">
            <input
              type="text"
              value={inputMessage}
              onChange={(e) => setInputMessage(e.target.value)}
              onKeyPress={handleKeyPress}
              placeholder="Type a message..."
              disabled={isLoading}
            />
            <button onClick={sendMessage} disabled={isLoading}>
              Send
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default App
