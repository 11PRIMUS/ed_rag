import { useState } from 'react'
import './App.css'

function App() {
  const [isChatOpen, setIsChatOpen] = useState(false)
  const [messages, setMessages] = useState([])
  const [inputMessage, setInputMessage] = useState('')
  const [isLoading, setIsLoading] = useState(false)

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
      const response = await fetch('https://api.example.com/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: inputMessage }),
      })

      const data = await response.json()
      const botMessage = { text: data.response || 'Sorry, I could not process that.', sender: 'bot' }
      setMessages(prev => [...prev, botMessage])
    } catch (error) {
      const errorMessage = { text: 'API Connect nai hai.', sender: 'bot' }
      setMessages(prev => [...prev, errorMessage])
    } finally {
      setIsLoading(false)
    }
  }

  const handleKeyPress = (e) => {
    if (e.key === 'Enter') sendMessage()
  }

  return (
    <>
      <div className="chat-launcher" onClick={toggleChat}>
        <img src="/src/assets/robot-removebg-preview.png" className="launcher-avatar" />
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
    </>
  )
}

export default App
