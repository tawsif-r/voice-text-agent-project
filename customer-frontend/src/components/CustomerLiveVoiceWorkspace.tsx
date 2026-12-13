import { useEffect, useRef, useState } from 'react'
import { createCustomerLiveVoiceSocket } from '../customer-services/customerLiveVoiceApi'
import './CustomerLiveVoiceWorkspace.css'

type ConversationStatus =
  | 'idle'
  | 'connecting'
  | 'listening'
  | 'thinking'
  | 'speaking'
  | 'error'

type ServerEvent = {
  type: string
  text?: string
  message?: string
  request_id?: string
}

const OUTPUT_SAMPLE_RATE = 24000
const CONNECTION_TIMEOUT_MS = 20000
const MAX_SOCKET_BUFFER_BYTES = 256 * 1024

function statusLabel(status: ConversationStatus): string {
  const labels: Record<ConversationStatus, string> = {
    idle: 'Ready',
    connecting: 'Connecting',
    listening: 'Listening',
    thinking: 'Thinking',
    speaking: 'Speaking',
    error: 'Connection error',
  }

  return labels[status]
}

export default function CustomerLiveVoiceWorkspace() {
  const [status, setStatus] = useState<ConversationStatus>('idle')
  const [isMuted, setIsMuted] = useState(false)
  const [customerTranscript, setCustomerTranscript] = useState('')
  const [assistantTranscript, setAssistantTranscript] = useState('')
  const [errorMessage, setErrorMessage] = useState('')
  const [requestId, setRequestId] = useState('')

  const socketRef = useRef<WebSocket | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null)
  const workletRef = useRef<AudioWorkletNode | null>(null)

  const playbackNodesRef = useRef<Set<AudioBufferSourceNode>>(new Set())
  const nextPlaybackTimeRef = useRef(0)

  const mutedRef = useRef(false)
  const mountedRef = useRef(true)
  const connectedRef = useRef(false)

  const connectedResolveRef = useRef<(() => void) | null>(null)
  const connectedRejectRef = useRef<((error: Error) => void) | null>(null)
  const connectionTimerRef = useRef<number | null>(null)

  const stopPlayback = () => {
    playbackNodesRef.current.forEach((node) => {
      try {
        node.stop()
      } catch {
        // The audio node may already have stopped.
      }
    })

    playbackNodesRef.current.clear()
    nextPlaybackTimeRef.current = 0
  }

  const cleanup = async () => {
    connectedRef.current = false

    if (connectionTimerRef.current !== null) {
      window.clearTimeout(connectionTimerRef.current)
      connectionTimerRef.current = null
    }

    connectedResolveRef.current = null
    connectedRejectRef.current = null

    const socket = socketRef.current
    socketRef.current = null

    if (socket) {
      socket.onopen = null
      socket.onmessage = null
      socket.onerror = null
      socket.onclose = null

      if (
        socket.readyState !== WebSocket.CLOSED &&
        socket.readyState !== WebSocket.CLOSING
      ) {
        socket.close(1000, 'Conversation ended')
      }
    }

    if (workletRef.current) {
      workletRef.current.port.onmessage = null
      workletRef.current.disconnect()
      workletRef.current = null
    }

    sourceRef.current?.disconnect()
    sourceRef.current = null

    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null

    stopPlayback()

    const audioContext = audioContextRef.current
    audioContextRef.current = null

    if (audioContext && audioContext.state !== 'closed') {
      try {
        await audioContext.close()
      } catch {
        // The context may already be closed.
      }
    }

    mutedRef.current = false

    if (mountedRef.current) {
      setIsMuted(false)
    }
  }

  const playPcmAudio = (audioData: ArrayBuffer) => {
    const audioContext = audioContextRef.current

    if (!audioContext || audioContext.state === 'closed') return
    if (audioData.byteLength < 2 || audioData.byteLength % 2 !== 0) return

    const pcm = new Int16Array(audioData)
    const samples = new Float32Array(pcm.length)

    for (let index = 0; index < pcm.length; index += 1) {
      samples[index] = pcm[index] / 32768
    }

    const audioBuffer = audioContext.createBuffer(
      1,
      samples.length,
      OUTPUT_SAMPLE_RATE,
    )

    audioBuffer.copyToChannel(samples, 0)

    const source = audioContext.createBufferSource()
    source.buffer = audioBuffer
    source.connect(audioContext.destination)

    const startAt = Math.max(
      audioContext.currentTime + 0.02,
      nextPlaybackTimeRef.current,
    )

    playbackNodesRef.current.add(source)

    source.onended = () => {
      playbackNodesRef.current.delete(source)

      if (
        playbackNodesRef.current.size === 0 &&
        mountedRef.current &&
        socketRef.current?.readyState === WebSocket.OPEN
      ) {
        setStatus('listening')
      }
    }

    source.start(startAt)
    nextPlaybackTimeRef.current = startAt + audioBuffer.duration
  }

  const handleServerMessage = (event: MessageEvent) => {
    if (event.data instanceof ArrayBuffer) {
      playPcmAudio(event.data)

      if (mountedRef.current) {
        setStatus('speaking')
      }

      return
    }

    if (typeof event.data !== 'string') return

    let message: ServerEvent

    try {
      message = JSON.parse(event.data) as ServerEvent
    } catch {
      return
    }

    switch (message.type) {
      case 'connected':
        connectedRef.current = true

        if (message.request_id && mountedRef.current) {
          setRequestId(message.request_id)
        }

        if (connectionTimerRef.current !== null) {
          window.clearTimeout(connectionTimerRef.current)
          connectionTimerRef.current = null
        }

        connectedResolveRef.current?.()
        connectedResolveRef.current = null
        connectedRejectRef.current = null
        break

      case 'input_transcription':
        if (message.text && mountedRef.current) {
          setCustomerTranscript((previous) =>
            previous ? `${previous} ${message.text}` : message.text!,
          )
          setStatus('thinking')
        }
        break

      case 'output_transcription':
        if (message.text && mountedRef.current) {
          setAssistantTranscript((previous) =>
            previous ? `${previous} ${message.text}` : message.text!,
          )
          setStatus('speaking')
        }
        break

      case 'interrupted':
        stopPlayback()

        if (mountedRef.current) {
          setStatus('listening')
        }
        break

      case 'error':
        connectedRejectRef.current?.(
          new Error(message.message || 'The live voice service reported an error.'),
        )

        if (mountedRef.current) {
          setErrorMessage(
            message.message || 'The live voice service reported an error.',
          )
          setStatus('error')
        }
        break

      default:
        break
    }
  }

  const startConversation = async () => {
    if (socketRef.current || status === 'connecting') return

    setErrorMessage('')
    setCustomerTranscript('')
    setAssistantTranscript('')
    setRequestId('')
    setStatus('connecting')

    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error(
          'Microphone access is unavailable. Use localhost or HTTPS.',
        )
      }

      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      })

      streamRef.current = stream

      const audioContext = new AudioContext({
        latencyHint: 'interactive',
      })

      audioContextRef.current = audioContext

      await audioContext.audioWorklet.addModule(
        '/customer-audio-worklet.js',
      )

      await audioContext.resume()

      const socket = createCustomerLiveVoiceSocket()
      socketRef.current = socket
      socket.binaryType = 'arraybuffer'
      socket.onmessage = handleServerMessage

      await new Promise<void>((resolve, reject) => {
        connectedResolveRef.current = resolve
        connectedRejectRef.current = reject

        connectionTimerRef.current = window.setTimeout(() => {
          reject(new Error('Live connection timed out. Please try again.'))
        }, CONNECTION_TIMEOUT_MS)

        socket.onerror = () => {
          reject(new Error('Could not connect to the live voice service.'))
        }

        socket.onclose = () => {
          if (!connectedRef.current) {
            reject(new Error('The live voice connection closed unexpectedly.'))
          } else if (mountedRef.current) {
            setErrorMessage('The live voice connection was lost.')
            setStatus('error')
            void cleanup()
          }
        }
      })

      if (!connectedRef.current || socket.readyState !== WebSocket.OPEN) {
        throw new Error('The live voice session was not established.')
      }

      const source = audioContext.createMediaStreamSource(stream)
      sourceRef.current = source

      const worklet = new AudioWorkletNode(
        audioContext,
        'customer-pcm16-processor',
        {
          numberOfInputs: 1,
          numberOfOutputs: 1,
          outputChannelCount: [1],
        },
      )

      workletRef.current = worklet

      worklet.port.onmessage = (event: MessageEvent) => {
        const activeSocket = socketRef.current

        if (
          event.data?.type !== 'audio' ||
          mutedRef.current ||
          !connectedRef.current ||
          !activeSocket ||
          activeSocket.readyState !== WebSocket.OPEN
        ) {
          return
        }

        if (activeSocket.bufferedAmount > MAX_SOCKET_BUFFER_BYTES) {
          return
        }

        const buffer = event.data.buffer as ArrayBuffer

        if (buffer.byteLength > 0) {
          activeSocket.send(buffer)
        }
      }

      source.connect(worklet)
      worklet.connect(audioContext.destination)

      if (mountedRef.current) {
        setStatus('listening')
      }
    } catch (error) {
      await cleanup()

      if (mountedRef.current) {
        setStatus('error')
        setErrorMessage(
          error instanceof Error
            ? error.message
            : 'Could not start the live conversation.',
        )
      }
    }
  }

  const toggleMute = () => {
    const nextMuted = !mutedRef.current

    mutedRef.current = nextMuted

    streamRef.current?.getAudioTracks().forEach((track) => {
      track.enabled = !nextMuted
    })

    setIsMuted(nextMuted)
  }

  const endConversation = async () => {
    await cleanup()

    if (mountedRef.current) {
      setStatus('idle')
      setCustomerTranscript('')
      setAssistantTranscript('')
      setErrorMessage('')
      setRequestId('')
    }
  }

  useEffect(() => {
    mountedRef.current = true

    return () => {
      mountedRef.current = false
      void cleanup()
    }
  }, [])

  const isActive =
    status === 'listening' ||
    status === 'thinking' ||
    status === 'speaking'

  return (
    <section className="customer-live-workspace">
      <header className="customer-live-header">
        <div className="customer-live-brand">
          <span className="customer-live-brand-mark">V</span>
          <div>
            <h1>VoiceNest</h1>
            <p>Live customer assistant</p>
          </div>
        </div>

        <div
          className={`customer-live-status customer-live-status--${status}`}
          role="status"
          aria-live="polite"
        >
          <span className="customer-live-status-dot" />
          {statusLabel(status)}
        </div>
      </header>

      <main className="customer-live-main">
        <div className={`customer-live-orb customer-live-orb--${status}`}>
          <div className="customer-live-orb-inner">
            <span className="customer-live-orb-label">
              {status === 'idle'
                ? 'VOICE'
                : status === 'connecting'
                  ? 'CONNECTING'
                  : status === 'listening'
                    ? 'LISTENING'
                    : status === 'thinking'
                      ? 'THINKING'
                      : status === 'speaking'
                        ? 'SPEAKING'
                        : 'ERROR'}
            </span>
          </div>
        </div>

        <h2>Talk naturally with VoiceNest</h2>

        <p className="customer-live-description">
          Start a live conversation with your AI-powered customer assistant.
        </p>

        {errorMessage && (
          <div className="customer-live-error" role="alert">
            {errorMessage}
          </div>
        )}

        <div className="customer-live-controls">
          {status === 'idle' || status === 'error' ? (
            <button
              type="button"
              className="customer-live-button customer-live-button--primary"
              onClick={startConversation}
            >
              Start Conversation
            </button>
          ) : status === 'connecting' ? (
            <button
              type="button"
              className="customer-live-button customer-live-button--primary"
              disabled
            >
              Connecting...
            </button>
          ) : (
            <>
              <button
                type="button"
                className="customer-live-button customer-live-button--secondary"
                onClick={toggleMute}
              >
                {isMuted ? 'Unmute' : 'Mute'}
              </button>

              <button
                type="button"
                className="customer-live-button customer-live-button--danger"
                onClick={endConversation}
              >
                End Conversation
              </button>
            </>
          )}
        </div>

        <div className="customer-live-transcripts">
          <article className="customer-live-transcript">
            <span className="customer-live-transcript-label">
              YOU
            </span>
            <p>
              {customerTranscript || 'Your conversation will appear here.'}
            </p>
          </article>

          <article className="customer-live-transcript">
            <span className="customer-live-transcript-label">
              VOICENEST
            </span>
            <p>
              {assistantTranscript || 'The assistant response will appear here.'}
            </p>
          </article>
        </div>

        {requestId && (
          <p className="customer-live-request-id">
            Session reference: {requestId}
          </p>
        )}

        {isActive && (
          <p className="customer-live-privacy">
            Live session only. Conversation content is not saved by this interface.
          </p>
        )}
      </main>
    </section>
  )
}
