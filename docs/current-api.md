# VoiceNest — Verified API Reference

> **Note:** Legacy `docs/api.md` is preserved untouched. This document reflects the actual endpoints and schemas in the current codebase.

---

## 1. VoiceNest FastAPI (`backend/stt_service.py`)

Default local base URL: `http://127.0.0.1:8000` (Swagger UI at `/docs`).

### Mounted Endpoints (`IMPLEMENTED`, `CODE READ`)

#### `POST /transcribe`
Accepts an uploaded audio file and returns a transcription via `backend/transcribe.py` (`transcribe_audio`).
- **Content-Type:** `multipart/form-data`
- **Form fields:**
  - `file` (`UploadFile`, required)
  - `language` (`str`, optional, default `""`)
- **Response (`200 OK`):** JSON returned by `transcribe_audio()`, plus `X-Request-ID` response header.
- **Error (`500`):** `{"detail": "Transcription failed. Request ID: <uuid>"}`.

### Unmounted / Partial Endpoints (`PARTIAL`, `CODE READ`)

| Route | Defined In | Current Status in `backend/stt_service.py` |
|---|---|---|
| `WS /customer/live` | `backend/customer_live_voice.py` (`router`) | Imported as `customer_live_voice_router`, **not mounted** (`app.include_router` missing; reason `UNKNOWN`) |
| `POST /customer/voice` | Called by `customer-frontend/src/customer-services/customerVoiceApi.ts` | Helper modules imported (`customer_faster_whisper`, `gemini_llm`, `customer_tts`), route **not defined** (reason `UNKNOWN`) |
| `POST /recordings`, `GET /recordings`, `GET /recordings/{recording_id}/audio` | `backend/customer_recordings.py` (`router`) | Import commented out (`# rom backend.customer_recordings ...`) |

---

## 2. Browser Live Voice WebSocket Protocol (`WS /customer/live`)

*(Defined in `backend/customer_live_voice.py`; requires mounting `customer_live_voice_router` in `stt_service.py` to accept connections.)*

*(Mermaid diagram — unchecked: `mmdc` CLI is not installed in this environment.)*

```mermaid
sequenceDiagram
    participant UI as CustomerLiveVoiceWorkspace
    participant Worklet as CustomerPcm16Processor
    participant WS as backend/customer_live_voice.py
    participant Gemini as Gemini Live API

    UI->>WS: WebSocket connect (/customer/live, Origin checked)
    WS->>Gemini: client.aio.live.connect(LIVE_MODEL)
    WS-->>UI: JSON {"type": "connected", "request_id": "..."}
    Worklet->>UI: 20ms 16kHz PCM16 Int16Array (640 bytes)
    UI->>WS: Binary frame (<= 64 KB)
    WS->>Gemini: send_realtime_input(audio/pcm;rate=16000)
    Gemini-->>WS: server_content (audio + transcriptions)
    WS-->>UI: JSON {"type": "input_transcription", "text": "..."}
    WS-->>UI: JSON {"type": "output_transcription", "text": "..."}
    WS-->>UI: Binary PCM16 audio frames
    Gemini-->>WS: server_content.interrupted = true
    WS-->>UI: JSON {"type": "interrupted"}
```

- **Origin check:** Rejects connections with WebSocket close code `1008` if `Origin` is not in `ALLOWED_ORIGINS`.
- **Missing API key:** Sends `{"type": "error", "message": "Voice service is not configured."}` and closes with `1011`.
- **Inbound client frames:** Binary PCM16 chunks (`<= 65536` bytes, 16 kHz mono).
- **Outbound server events:**
  - JSON: `connected`, `input_transcription`, `output_transcription`, `interrupted`, `error`.
  - Binary: Raw Gemini Live output audio bytes (`inline_data.data`).

---

## 3. Standalone RAG FastAPI (`RAG/backend/rag/api.py`)

Default local base URL: `http://127.0.0.1:8000` (`RAG_PORT=8000`, Swagger UI at `/docs`). `TrustedHostMiddleware` restricts `Host` and `Origin` to `localhost`, `127.0.0.1`, `testserver`.

### `GET /api/health` (`IMPLEMENTED`, `TESTS PASSED`, `LIVE VERIFIED` 2026-12-15)
- **Response (`200 OK`):** `{"status": "ok", "boxes": 1}` (`HealthResponse`).

### `POST /api/retrieve` (`IMPLEMENTED`, `TESTS PASSED`, `LIVE VERIFIED` 2026-12-15)
- **Request (`RetrieveBody`):**
  ```json
  {
    "company_id": "5838eebd7c0d462e9d0877e99b5513c4",
    "query": "What happens when Alice drinks from the bottle?",
    "language": "en",
    "top_k": 3
  }
  ```
  - `company_id`: 1–64 chars (maps to `box_id`). `query`: 1–4000 chars. `language`: optional (max 16 chars). `top_k`: optional (`1..20`).
  - Optional header `X-Gemini-Key`: per-request Gemini embedding key override (not service auth).
- **Response (`200 OK`, `RetrieveResponse`):**
  ```json
  {
    "success": true,
    "context": "...",
    "sources": ["alice_in_wonderland.md"],
    "scores": [0.7765, 0.7694, 0.7688]
  }
  ```
- **Errors:** `404` unknown `company_id`, `422` validation failure (e.g., blank `query`), `403` disallowed `Origin`, `400` disallowed `Host`.
