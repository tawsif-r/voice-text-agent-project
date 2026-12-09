const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
).replace(/\/+$/, '')

export function createCustomerLiveVoiceSocket(): WebSocket {
  const socketUrl = new URL(`${API_BASE_URL}/customer/live`)
  socketUrl.protocol = socketUrl.protocol === 'https:' ? 'wss:' : 'ws:'

  return new WebSocket(socketUrl)
}
