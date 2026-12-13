import { useEffect, useRef, useState } from "react";
import "./VoiceWorkspace.css";
import { createCustomerLiveVoiceSocket } from "../customer-services/customerLiveVoiceApi";

const WAVEFORM_BAR_COUNT = 32;
const OUTPUT_SAMPLE_RATE = 24000;
const CONNECTION_TIMEOUT = 15000;

type LiveVoiceEvent = {
  type: string;
  text?: string;
  message?: string;
  request_id?: string;
};

function appendText(previous: string, next: string) {
  if (!next?.trim()) return previous;

  return previous
    ? `${previous} ${next}`.trim()
    : next.trim();
}

function VoiceWorkspace() {
  const [isRecording, setIsRecording] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);

  const [error, setError] = useState("");
  const [elapsedTime, setElapsedTime] = useState(0);

  const [transcript, setTranscript] = useState("");
  const [aiResponse, setAiResponse] = useState("");

  const [waveform, setWaveform] = useState<number[]>(
    Array(WAVEFORM_BAR_COUNT).fill(4)
  );

  const socketRef = useRef<WebSocket | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const audioContextRef = useRef<AudioContext | null>(null);
  const microphoneSourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const audioWorkletRef = useRef<AudioWorkletNode | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);

  const animationFrameRef = useRef<number | null>(null);
  const recordingStartTimeRef = useRef<number | null>(null);

  const audioSourcesRef = useRef<Set<AudioBufferSourceNode>>(new Set());
  const nextPlaybackTimeRef = useRef(0);

  const intentionalCloseRef = useRef(false);

  useEffect(() => {
    if (!isRecording) return;

    const interval = window.setInterval(() => {
      if (recordingStartTimeRef.current !== null) {
        setElapsedTime(
          Math.floor(
            (Date.now() - recordingStartTimeRef.current) / 1000
          )
        );
      }
    }, 250);

    return () => window.clearInterval(interval);
  }, [isRecording]);

  const formatTime = (seconds: number) => {
    const minutes = Math.floor(seconds / 60);
    const remainingSeconds = seconds % 60;

    return `${String(minutes).padStart(2, "0")}:${String(
      remainingSeconds
    ).padStart(2, "0")}`;
  };

  const stopAudioPlayback = () => {
    audioSourcesRef.current.forEach((source) => {
      try {
        source.stop();
      } catch {
        // The source may already have stopped.
      }

      try {
        source.disconnect();
      } catch {
        // Ignore already disconnected sources.
      }
    });

    audioSourcesRef.current.clear();

    const audioContext = audioContextRef.current;

    nextPlaybackTimeRef.current = audioContext
      ? audioContext.currentTime
      : 0;
  };

  const playOutputAudio = (audioData: ArrayBuffer) => {
    const audioContext = audioContextRef.current;

    if (!audioContext || audioContext.state === "closed") return;

    if (audioData.byteLength < 2) return;

    const sampleCount = Math.floor(audioData.byteLength / 2);

    const audioBuffer = audioContext.createBuffer(
      1,
      sampleCount,
      OUTPUT_SAMPLE_RATE
    );

    const channelData = audioBuffer.getChannelData(0);
    const dataView = new DataView(audioData);

    for (let index = 0; index < sampleCount; index++) {
      const sample = dataView.getInt16(index * 2, true);
      channelData[index] = sample / 32768;
    }

    const source = audioContext.createBufferSource();

    source.buffer = audioBuffer;
    source.connect(audioContext.destination);

    const startTime = Math.max(
      audioContext.currentTime + 0.02,
      nextPlaybackTimeRef.current
    );

    nextPlaybackTimeRef.current =
      startTime + audioBuffer.duration;

    audioSourcesRef.current.add(source);

    source.onended = () => {
      audioSourcesRef.current.delete(source);
      source.disconnect();
    };

    source.start(startTime);
  };

  const updateWaveform = () => {
    const analyser = analyserRef.current;

    if (!analyser) return;

    const frequencyData = new Uint8Array(
      analyser.frequencyBinCount
    );

    let lastUpdate = 0;

    const animate = (timestamp: number) => {
      if (!analyserRef.current) return;

      analyser.getByteFrequencyData(frequencyData);

      if (timestamp - lastUpdate >= 50) {
        const bars = Array.from(
          { length: WAVEFORM_BAR_COUNT },
          (_, index) => {
            const position = Math.floor(
              (index / WAVEFORM_BAR_COUNT) * frequencyData.length
            );

            const volume = frequencyData[position] || 0;

            return Math.max(
              4,
              Math.min(60, (volume / 255) * 60)
            );
          }
        );

        setWaveform(bars);
        lastUpdate = timestamp;
      }

      animationFrameRef.current =
        requestAnimationFrame(animate);
    };

    animationFrameRef.current =
      requestAnimationFrame(animate);
  };

  const cleanupAudio = async () => {
    if (animationFrameRef.current !== null) {
      cancelAnimationFrame(animationFrameRef.current);
      animationFrameRef.current = null;
    }

    stopAudioPlayback();

    audioWorkletRef.current?.port.close();
    audioWorkletRef.current?.disconnect();
    audioWorkletRef.current = null;

    microphoneSourceRef.current?.disconnect();
    microphoneSourceRef.current = null;

    analyserRef.current?.disconnect();
    analyserRef.current = null;

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => {
        track.stop();
      });

      streamRef.current = null;
    }

    const audioContext = audioContextRef.current;
    audioContextRef.current = null;

    if (audioContext && audioContext.state !== "closed") {
      await audioContext.close();
    }

    setWaveform(Array(WAVEFORM_BAR_COUNT).fill(4));
  };

  const handleSocketMessage = (event: MessageEvent) => {
    if (event.data instanceof ArrayBuffer) {
      playOutputAudio(event.data);
      return;
    }

    if (event.data instanceof Blob) {
      void event.data.arrayBuffer().then(playOutputAudio);
      return;
    }

    if (typeof event.data !== "string") return;

    let message: LiveVoiceEvent;

    try {
      message = JSON.parse(event.data) as LiveVoiceEvent;
    } catch {
      console.error("Invalid live voice event received.");
      return;
    }

    switch (message.type) {
      case "connected":
        break;

      case "input_transcription":
        if (message.text) {
          setTranscript((previous) =>
            appendText(previous, message.text!)
          );
        }
        break;

      case "output_transcription":
        if (message.text) {
          setAiResponse((previous) =>
            appendText(previous, message.text!)
          );
        }
        break;

      case "interrupted":
        stopAudioPlayback();
        break;

      case "error":
        setError(
          message.message || "The live voice service returned an error."
        );
        break;

      default:
        console.warn("Unknown live voice event:", message.type);
    }
  };

  const waitForConnection = (socket: WebSocket) => {
    return new Promise<void>((resolve, reject) => {
      const timeout = window.setTimeout(() => {
        reject(new Error("Live voice connection timed out."));
      }, CONNECTION_TIMEOUT);

      const originalHandler = socket.onmessage;

      const cleanup = () => {
        window.clearTimeout(timeout);
        socket.removeEventListener("close", handleClose);
        socket.removeEventListener("error", handleError);
      };

      const handleClose = () => {
        cleanup();
        reject(new Error("Live voice connection closed."));
      };

      const handleError = () => {
        cleanup();
        reject(new Error("Could not connect to the live voice service."));
      };

      socket.addEventListener("close", handleClose, { once: true });
      socket.addEventListener("error", handleError, { once: true });

      socket.onmessage = (event) => {
        handleSocketMessage(event);

        if (typeof event.data !== "string") return;

        try {
          const message = JSON.parse(event.data) as LiveVoiceEvent;

          if (message.type === "connected") {
            cleanup();
            resolve();
          }

          if (message.type === "error") {
            cleanup();
            reject(
              new Error(
                message.message || "Live voice connection failed."
              )
            );
          }
        } catch {
          // Other messages are handled by handleSocketMessage.
        }
      };

      // Preserve the handler reference for clarity.
      void originalHandler;
    });
  };

  const startTalking = async () => {
    let socket: WebSocket | null = null;

    try {
      setError("");
      setTranscript("");
      setAiResponse("");
      setElapsedTime(0);
      setWaveform(Array(WAVEFORM_BAR_COUNT).fill(4));

      setIsConnecting(true);
      intentionalCloseRef.current = false;

      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("Microphone access is not supported.");
      }

      if (!window.AudioContext || !window.AudioWorkletNode) {
        throw new Error(
          "Your browser does not support live audio streaming."
        );
      }

      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      streamRef.current = stream;

      const audioContext = new AudioContext();

      audioContextRef.current = audioContext;

      await audioContext.resume();

      await audioContext.audioWorklet.addModule(
        "/customer-audio-worklet.js"
      );

      socket = createCustomerLiveVoiceSocket();
      socket.binaryType = "arraybuffer";
      socketRef.current = socket;

      await waitForConnection(socket);

      if (socket.readyState !== WebSocket.OPEN) {
        throw new Error("Live voice connection is no longer available.");
      }

      const microphoneSource =
        audioContext.createMediaStreamSource(stream);

      microphoneSourceRef.current = microphoneSource;

      const analyser = audioContext.createAnalyser();

      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.75;

      analyserRef.current = analyser;

      const workletNode = new AudioWorkletNode(
        audioContext,
        "customer-pcm16-processor"
      );

      audioWorkletRef.current = workletNode;

      workletNode.port.onmessage = (event: MessageEvent) => {
        const message = event.data as {
          type?: string;
          buffer?: ArrayBuffer;
        };

        if (
          message.type !== "audio" ||
          !(message.buffer instanceof ArrayBuffer)
        ) {
          return;
        }

        if (socket?.readyState === WebSocket.OPEN) {
          socket.send(message.buffer);
        }
      };

      microphoneSource.connect(analyser);
      microphoneSource.connect(workletNode);

      // The worklet outputs silence to the destination.
      // This keeps the audio graph active without playing microphone audio.
      workletNode.connect(audioContext.destination);

      updateWaveform();

      recordingStartTimeRef.current = Date.now();

      setIsConnecting(false);
      setIsRecording(true);

    } catch (err) {
      console.error("Could not start live voice:", err);

      intentionalCloseRef.current = true;

      if (socket && socket.readyState !== WebSocket.CLOSED) {
        socket.close();
      }

      socketRef.current = null;

      await cleanupAudio();

      recordingStartTimeRef.current = null;

      setIsConnecting(false);
      setIsRecording(false);

      setError(
        err instanceof Error
          ? err.message
          : "Could not start the live voice session."
      );
    }
  };

  const endConversation = async () => {
    intentionalCloseRef.current = true;

    if (recordingStartTimeRef.current !== null) {
      setElapsedTime(
        Math.floor(
          (Date.now() - recordingStartTimeRef.current) / 1000
        )
      );
    }

    recordingStartTimeRef.current = null;

    const socket = socketRef.current;
    socketRef.current = null;

    if (socket && socket.readyState !== WebSocket.CLOSED) {
      socket.close(1000, "Customer ended the conversation.");
    }

    await cleanupAudio();

    setIsRecording(false);
    setIsConnecting(false);
  };

  useEffect(() => {
    const socket = socketRef.current;

    if (!socket) return;

    socket.onclose = () => {
      socketRef.current = null;

      if (intentionalCloseRef.current) return;

      recordingStartTimeRef.current = null;

      setIsRecording(false);
      setIsConnecting(false);
      setError("The live voice connection was closed.");

      void cleanupAudio();
    };

    return () => {
      intentionalCloseRef.current = true;

      const activeSocket = socketRef.current;
      socketRef.current = null;

      if (
        activeSocket &&
        activeSocket.readyState !== WebSocket.CLOSED
      ) {
        activeSocket.close();
      }

      recordingStartTimeRef.current = null;

      void cleanupAudio();
    };
  }, [isRecording]);

  return (
    <section className="voice-workspace">
      <div className="workspace-container">
        <div className="workspace-header">
          <span className="workspace-label">
            VOICE WORKSPACE
          </span>

          <h2>
            Your voice,
            <span> your words.</span>
          </h2>

          <p>
            Speak naturally and have a real-time conversation
            with your AI assistant.
          </p>
        </div>

        <div className="recording-card">
          <div
            className={`recording-indicator ${
              isRecording ? "active" : ""
            }`}
          >
            <span />

            {isConnecting
              ? "Connecting to AI..."
              : isRecording
                ? "Live conversation"
                : "Ready to talk"}
          </div>

          <div className="microphone-icon" aria-hidden="true">
            <svg
              viewBox="0 0 24 24"
              width="38"
              height="38"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <rect x="9" y="2" width="6" height="13" rx="3" />
              <path d="M5 10v2a7 7 0 0 0 14 0v-2" />
              <path d="M12 19v3" />
              <path d="M8 22h8" />
            </svg>
          </div>

          <h3>
            {isConnecting
              ? "Connecting..."
              : isRecording
                ? "I'm listening..."
                : "Start a conversation"}
          </h3>

          <p>
            {isConnecting
              ? "Preparing your microphone and connecting to the AI assistant."
              : isRecording
                ? "Speak naturally. Your AI assistant can respond while the conversation continues."
                : "Start talking and your AI assistant will respond in real time."}
          </p>

          {isRecording && (
            <div className="recording-timer">
              {formatTime(elapsedTime)}
            </div>
          )}

          <div
            className={`recording-waveform ${
              isRecording ? "active" : ""
            }`}
            aria-label="Live microphone audio waveform"
          >
            {waveform.map((height, index) => (
              <span
                key={index}
                style={{ height: `${height}px` }}
              />
            ))}
          </div>

          <div className="recording-actions">
            {!isRecording ? (
              <button
                className="record-button"
                onClick={startTalking}
                disabled={isConnecting}
                type="button"
              >
                <span className="record-dot" />
                {isConnecting ? "Connecting..." : "Start Talking"}
              </button>
            ) : (
              <button
                className="stop-button"
                onClick={endConversation}
                type="button"
              >
                End Conversation
              </button>
            )}
          </div>

          {error && (
            <p className="recording-error" role="alert">
              {error}
            </p>
          )}

          {isConnecting && (
            <p className="transcription-status">
              Establishing live connection...
            </p>
          )}

          {isRecording && (
            <p className="transcription-status">
              Live audio connection is active.
            </p>
          )}

          {transcript && (
            <div className="transcript-result">
              <h4>You said</h4>
              <p>{transcript}</p>
            </div>
          )}

          {aiResponse && (
            <div className="transcript-result">
              <h4>AI Response</h4>
              <p>{aiResponse}</p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

export default VoiceWorkspace;