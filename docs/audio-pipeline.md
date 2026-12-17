# VoiceNest — Audio Pipeline & Session Lifecycle

VoiceNest implements two separate real-time audio pipelines (Browser WebSocket and SIP/RTP), both connecting to Gemini Live (`GEMINI_LIVE_MODEL`, default `gemini-3.1-flash-live-preview`).

---

## 1. Browser Live Voice Audio Pipeline (`PARTIAL` — router unmounted in `stt_service.py`)

- **Capture (`customer-frontend/public/customer-audio-worklet.js`):**
  - `CustomerPcm16Processor` (`AudioWorkletProcessor`) mixes input channels to mono, linearly resamples from the browser `AudioContext` `sampleRate` to **16,000 Hz**, converts float32 to signed **16-bit PCM (`Int16Array`)**, and posts 320-sample (**20 ms**, 640-byte) chunks via `port.postMessage`.
- **Transport (`backend/customer_live_voice.py`):**
  - `customer_live_voice()` accepts binary WebSocket frames (max `MAX_AUDIO_CHUNK_BYTES = 64 * 1024`) and forwards them to Gemini Live as `audio/pcm;rate=16000`.
  - Gemini Live audio responses (`inline_data.data`) are sent back as binary WebSocket frames via `websocket.send_bytes(audio_data)`.
- **Interruption (`barge-in`):**
  - When `server_content.interrupted` is `True`, `customer_live_voice()` sends `{"type": "interrupted"}` JSON so `CustomerLiveVoiceWorkspace.tsx` stops queued audio playback.

---

## 2. SIP / RTP Audio Pipeline (`IMPLEMENTED`, `LIVE VERIFIED` 2026-12-15 for greeting, interruption & conversation)

### Sample Rates & Formats
| Segment | Sample Rate | Format / Codec | Module |
|---|---|---|---|
| SIP / RTP wire | 8,000 Hz | G.711 PCMU (ulaw) / PCMA (alaw), 20 ms frames | `backend/sip_agent/rtp_session.py` |
| RTP ↔ Bridge | 8,000 Hz | Signed 16-bit PCM (`PCM16`) | `backend/sip_agent/audio_utils.py` (`resample_pcm16`) |
| Bridge → Gemini Live | 16,000 Hz | `audio/pcm;rate=16000` (PCM16) | `backend/sip_live_bridge.py` (`_on_rtp_audio`, `_send_audio_loop`) |
| Gemini Live → Bridge | 24,000 Hz | PCM16 (`inline_data.data`) | `backend/sip_live_bridge.py` (`_receive_gemini_loop`) |

### Session Lifecycle (`SipLiveBridge`)
1. **Call Answered:** `SIPClient._handle_invite()` responds `100 Trying` → `180 Ringing` → `200 OK` (SDP) and starts `RTPSession`.
2. **Bridge Start:** `VoiceNestSIPApp._on_call_started()` creates `SipLiveBridge` and attaches `rtp_session.on_audio_frame = _on_rtp_audio`.
3. **Gemini Connect & Greeting:** `_run_session()` connects to Gemini Live, starts `_send_audio_loop` and `_receive_gemini_loop`, and calls `_send_initial_greeting()` once (`_greeted` stays `False` if sending fails).
4. **Continuous Streaming & Barge-in:**
   - Inbound RTP frames (`_audio_queue`, `maxsize=100`, drops oldest on overflow) stream to Gemini.
   - If `content.interrupted` is `True`: `self.rtp.clear_outbound()` flushes queued outbound RTP frames, `_cancel_pending_hangup()` aborts any pending farewell hangup, and `tool_call_cancellation` cancels pending RAG tasks.
5. **Farewell & Hangup (`end_call`):**
   - When Gemini calls `end_call`, `_hangup_pending` is set; once `content.turn_complete` arrives, `_wait_and_hangup()` polls `self.rtp.is_playing()` until the outbound RTP queue is empty (+200 ms tail), then triggers `self.on_hangup(call_id)` → `SIPClient.hangup()` (SIP `BYE`).
6. **Cleanup:** On `BYE` or session end, `_cleanup_bridge()` cancels tasks, closes Gemini client, and logs `sip_live_disconnected` (`duration_ms`, `audio_packets_in`, `audio_chunks_out`).
