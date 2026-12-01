import { useEffect, useRef, useState } from "react";
import "./VoiceWorkspace.css";
import { sendCustomerVoice } from "../customer-services/customerVoiceApi";
import axios from "axios";

const WAVEFORM_BAR_COUNT = 32;

const SUPPORTED_AUDIO_MIME_TYPES = [
  "audio/webm;codecs=opus",
  "audio/ogg;codecs=opus",
  "audio/mp4",
];

function VoiceWorkspace() {
  const [isRecording, setIsRecording] = useState(false);
  const [audioURL, setAudioURL] = useState<string | null>(null);
  const [ttsAudioURL, setTtsAudioURL] = useState<string | null>(null);

  const [error, setError] = useState("");
  const [elapsedTime, setElapsedTime] = useState(0);
  const [isUploading, setIsUploading] = useState(false);

  const [transcript, setTranscript] = useState("");
  const [detectedLanguage, setDetectedLanguage] = useState("");
  const [aiResponse, setAiResponse] = useState("");

  const [transcriptionStatus, setTranscriptionStatus] = useState<
    "success" | "failed" | ""
  >("");

  const [waveform, setWaveform] = useState<number[]>(
    Array(WAVEFORM_BAR_COUNT).fill(4)
  );

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);

  const streamRef = useRef<MediaStream | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const animationFrameRef = useRef<number | null>(null);

  const recordingStartTimeRef = useRef<number | null>(null);

  const abortControllerRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);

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

  const cleanupAudio = () => {
    if (animationFrameRef.current !== null) {
      cancelAnimationFrame(animationFrameRef.current);
      animationFrameRef.current = null;
    }

    if (audioContextRef.current) {
      void audioContextRef.current.close();
      audioContextRef.current = null;
    }

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }

    setWaveform(Array(WAVEFORM_BAR_COUNT).fill(4));
  };

  const startWaveform = (stream: MediaStream) => {
    const audioContext = new AudioContext();
    const analyser = audioContext.createAnalyser();

    analyser.fftSize = 256;
    analyser.smoothingTimeConstant = 0.75;

    const microphone = audioContext.createMediaStreamSource(stream);
    microphone.connect(analyser);

    audioContextRef.current = audioContext;

    const frequencyData = new Uint8Array(analyser.frequencyBinCount);
    let lastUpdate = 0;

    const updateWaveform = (timestamp: number) => {
      analyser.getByteFrequencyData(frequencyData);

      if (timestamp - lastUpdate >= 50) {
        const bars = Array.from(
          { length: WAVEFORM_BAR_COUNT },
          (_, index) => {
            const position = Math.floor(
              (index / WAVEFORM_BAR_COUNT) * frequencyData.length
            );

            const volume = frequencyData[position] || 0;

            return Math.max(4, Math.min(60, (volume / 255) * 60));
          }
        );

        setWaveform(bars);
        lastUpdate = timestamp;
      }

      animationFrameRef.current =
        requestAnimationFrame(updateWaveform);
    };

    animationFrameRef.current =
      requestAnimationFrame(updateWaveform);
  };

  const uploadCustomerRecording = async (audioBlob: Blob) => {
    const controller = new AbortController();
    const currentRequestId = ++requestIdRef.current;

    abortControllerRef.current = controller;

    setIsUploading(true);
    setError("");
    setTranscript("");
    setDetectedLanguage("");
    setAiResponse("");
    setTtsAudioURL(null);
    setTranscriptionStatus("");

    try {
      console.log("Uploading audio MIME type:", audioBlob.type);
      console.log("Uploading audio size:", audioBlob.size);

      const result = await sendCustomerVoice(
        audioBlob,
        controller.signal
      );

      if (
        controller.signal.aborted ||
        currentRequestId !== requestIdRef.current
      ) {
        return;
      }

      console.log("Customer voice processing completed.");
      console.log("Detected language:", result.language);
      console.log("Transcript received:", Boolean(result.transcript));

      setTranscript(result.transcript || "");
      setDetectedLanguage(result.language || "unknown");
      setAiResponse(result.response || "");

      if (result.audio_base64 && result.audio_mime_type) {
        const audioURL = `data:${result.audio_mime_type};base64,${result.audio_base64}`;
        setTtsAudioURL(audioURL);
      }

      setTranscriptionStatus("success");

    } catch (err) {
      if (
        controller.signal.aborted ||
        axios.isCancel(err) ||
        currentRequestId !== requestIdRef.current
      ) {
        return;
      }

      console.error("Customer voice processing failed:", err);

      setTranscriptionStatus("failed");

      setError(
        axios.isAxiosError(err)
          ? err.response?.data?.detail || err.message
          : err instanceof Error
            ? err.message
            : "Voice processing failed."
      );

    } finally {
      if (currentRequestId === requestIdRef.current) {
        abortControllerRef.current = null;
        setIsUploading(false);
      }
    }
  };

  const cancelProcessing = () => {
    requestIdRef.current++;

    abortControllerRef.current?.abort();
    abortControllerRef.current = null;

    setIsUploading(false);
    setTranscriptionStatus("");
    setTranscript("");
    setDetectedLanguage("");
    setAiResponse("");
    setTtsAudioURL(null);
    setError("Voice processing cancelled.");
  };

  const startRecording = async () => {
    try {
      setError("");
      setAudioURL(null);
      setTtsAudioURL(null);
      setElapsedTime(0);

      setTranscript("");
      setDetectedLanguage("");
      setAiResponse("");
      setTranscriptionStatus("");

      setWaveform(Array(WAVEFORM_BAR_COUNT).fill(4));

      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("Microphone access is not supported.");
      }

      if (typeof MediaRecorder === "undefined") {
        throw new Error("Audio recording is not supported.");
      }

      // Find a recording format supported by this browser.
      const selectedMimeType = SUPPORTED_AUDIO_MIME_TYPES.find(
        (type) => MediaRecorder.isTypeSupported(type)
      );

      if (!selectedMimeType) {
        throw new Error(
          "No supported audio recording format found."
        );
      }

      const stream = await navigator.mediaDevices.getUserMedia({
        audio: true,
      });

      streamRef.current = stream;

      // Explicitly select the supported recording format.
      const mediaRecorder = new MediaRecorder(stream, {
        mimeType: selectedMimeType,
      });

      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];

      const recordingMimeType =
        mediaRecorder.mimeType || selectedMimeType;

      console.log("Selected recording MIME type:", selectedMimeType);
      console.log("Actual recording MIME type:", recordingMimeType);

      startWaveform(stream);

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onerror = (event) => {
        console.error("MediaRecorder error:", event);
        setError("An error occurred while recording audio.");
      };

      mediaRecorder.onstop = () => {
        const durationSeconds =
          recordingStartTimeRef.current !== null
            ? Math.floor(
                (Date.now() - recordingStartTimeRef.current) / 1000
              )
            : 0;

        setElapsedTime(durationSeconds);

        // Use the actual recorder MIME type.
        const audioBlob = new Blob(audioChunksRef.current, {
          type: recordingMimeType,
        });

        console.log("Recorded audio MIME type:", audioBlob.type);
        console.log("Recorded audio size:", audioBlob.size);

        if (audioBlob.size > 0) {
          const url = URL.createObjectURL(audioBlob);
          setAudioURL(url);

          void uploadCustomerRecording(audioBlob);
        } else {
          setError("No audio data was recorded.");
        }

        cleanupAudio();
        recordingStartTimeRef.current = null;
      };

      recordingStartTimeRef.current = Date.now();

      mediaRecorder.start();

      setIsRecording(true);

    } catch (err) {
      console.error("Recording error:", err);

      cleanupAudio();

      recordingStartTimeRef.current = null;
      setIsRecording(false);

      setError(
        err instanceof Error
          ? err.message
          : "Microphone access denied or unavailable."
      );
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current?.state === "recording") {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }
  };

  useEffect(() => {
    return () => {
      requestIdRef.current++;

      abortControllerRef.current?.abort();
      abortControllerRef.current = null;

      if (mediaRecorderRef.current?.state === "recording") {
        mediaRecorderRef.current.stop();
      }

      cleanupAudio();
    };
  }, []);

  useEffect(() => {
    return () => {
      if (audioURL) {
        URL.revokeObjectURL(audioURL);
      }
    };
  }, [audioURL]);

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
            Speak naturally and get an AI-powered voice response.
          </p>
        </div>

        <div className="recording-card">

          <div
            className={`recording-indicator ${
              isRecording ? "active" : ""
            }`}
          >
            <span></span>

            {isRecording
              ? "Recording in progress"
              : "Ready to record"}
          </div>

          <div className="microphone-icon">
            🎙️
          </div>

          <h3>
            {isRecording
              ? "Listening to your voice..."
              : "Start your recording"}
          </h3>

          <p>
            {isRecording
              ? "Speak naturally. Your recording is in progress."
              : "Click below and allow microphone access to begin."}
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
            aria-label="Microphone audio waveform"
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
                onClick={startRecording}
                disabled={isUploading}
                type="button"
              >
                <span className="record-dot"></span>

                {isUploading
                  ? "Processing Voice..."
                  : "Start Recording"}
              </button>
            ) : (
              <button
                className="stop-button"
                onClick={stopRecording}
                type="button"
              >
                Stop Recording
              </button>
            )}

            {isUploading && (
              <button
                className="cancel-button"
                onClick={cancelProcessing}
                type="button"
              >
                Cancel Processing
              </button>
            )}

          </div>

          {error && (
            <p className="recording-error">
              {error}
            </p>
          )}

          {audioURL && (
            <div className="audio-preview">
              <h4>Recording Preview</h4>
              <audio controls src={audioURL}></audio>
            </div>
          )}

          {isUploading && (
            <p className="transcription-status">
              Processing audio, generating AI response and speech...
            </p>
          )}

          {transcriptionStatus === "success" && (
            <>
              <div className="transcript-result">
                <h4>Transcript</h4>

                <p>
                  {transcript || "No speech was detected."}
                </p>

                {detectedLanguage && (
                  <p>
                    Language: {detectedLanguage}
                  </p>
                )}
              </div>

              {aiResponse && (
                <div className="transcript-result">
                  <h4>AI Response</h4>
                  <p>{aiResponse}</p>
                </div>
              )}

              {ttsAudioURL && (
                <div className="audio-preview">
                  <h4>AI Voice Response</h4>
                  <audio
                    controls
                    autoPlay
                    src={ttsAudioURL}
                  />
                </div>
              )}
            </>
          )}

          {transcriptionStatus === "failed" && (
            <p className="recording-error">
              Voice processing failed. Please try again.
            </p>
          )}

        </div>
      </div>
    </section>
  );
}

export default VoiceWorkspace;