# VoiceNest — Current System Architecture

> **Note:** Legacy `docs/architecture.md` (which described an unbuilt ASP.NET Core backend) is preserved untouched. This document describes the verified current codebase.

---

## 1. System Context Diagram

*(Mermaid diagram — unchecked: `mmdc` CLI is not installed in this environment.)*

```mermaid
flowchart LR
    Browser["Customer Browser\n(customer-frontend, :5173)"]
    Caller["SIP Caller\n(Softphone / Phone)"]
    PBX["MiniSIPServer PBX\n(UDP 192.168.3.210:5060)"]
    FastAPI["VoiceNest FastAPI\n(backend/stt_service.py, :8000)"]
    SIPRunner["VoiceNest SIP Runner\n(backend/sip_runner.py, UDP :5070)"]
    Bridge["SipLiveBridge\n(backend/sip_live_bridge.py)"]
    Gemini["Google Gemini API\n(STT / LLM / TTS / Live)"]
    RAG["RAG FastAPI Service\n(RAG/backend/rag, 127.0.0.1:8000)"]
    Logs["JSONL Logs\n(backend/logs/YYYY-MM-DD.jsonl)"]

    Browser -- "HTTP POST /transcribe\n(WS /customer/live unmounted)" --> FastAPI
    FastAPI --> Gemini
    FastAPI --> Logs

    Caller <-- "SIP / RTP" --> PBX
    PBX <-- "SIP INVITE/BYE (:5070)\nRTP (:10000-10100)" --> SIPRunner
    SIPRunner --> Bridge
    Bridge <-- "Bidirectional Audio + Tool Calls" --> Gemini
    Bridge -- "POST /api/retrieve\n(backend/rag_client.py)" --> RAG
    Bridge --> Logs
```

---

## 2. Application Components

### A. VoiceNest Backend (`backend/`)
- **HTTP API (`backend/stt_service.py`):** FastAPI app (`VoiceNest STT Service`) exposing `POST /transcribe` via `backend/transcribe.py`. Imports `customer_live_voice_router`, `customer_faster_whisper`, `gemini_llm`, and `customer_tts`, though those routes are not currently mounted.
- **Browser Live Voice (`backend/customer_live_voice.py`):** `APIRouter` defining `WS /customer/live` with origin allowlist validation (`ALLOWED_ORIGINS`) and bidirectional Gemini Live streaming (`gemini-3.1-flash-live-preview`).
- **SIP Runner (`backend/sip_runner.py`):** Standalone `asyncio` daemon (`VoiceNestSIPApp`) that registers `SIP_USERNAME` with MiniSIPServer via `SIPClient`, manages active calls, and creates one `SipLiveBridge` and `RagClient` session.
- **SIP & RTP Stack (`backend/sip_agent/`):**
  - `sip_client.py`: UDP SIP UA (`REGISTER` with Digest auth, `INVITE` → `100` → `180` → `200 OK`, `BYE`, `OPTIONS`, `ActiveCall`).
  - `rtp_session.py`: UDP RTP media loop (20 ms pacing, G.711 PCMU/PCMA, `clear_outbound()` for barge-in, `is_playing()` for playback drain).
  - `audio_utils.py`: G.711 ↔ PCM16 and `audioop.ratecv` resampling.
- **SIP-to-Gemini Bridge (`backend/sip_live_bridge.py`):** Connects `RTPSession` to Gemini Live (`gemini-3.1-flash-live-preview`), handles AI-initiated English greeting, Gemini Live `tool_call` (`search_company_knowledge`, `end_call`), `tool_call_cancellation`, and farewell audio drain before SIP `BYE`.
- **RAG HTTP Client (`backend/rag_client.py`):** `RagClient` wrapping `requests.Session` in `asyncio.to_thread()` for non-blocking `GET /api/health` and `POST /api/retrieve` calls.
- **Logging (`backend/app_logger.py`):** Thread-safe daily JSONL writer (`write_log`, `log_exception`) using `Asia/Dhaka` timestamps in `backend/logs/`.

### B. Customer Frontend (`customer-frontend/`)
- React 19 + TypeScript + Vite SPA (`customer-frontend/src/App.tsx`).
- Includes landing page, `VoiceWorkspace` (batch voice UI), `CustomerLiveVoiceWorkspace` (`/customer-live-test`), and `public/customer-audio-worklet.js` (`CustomerPcm16Processor`).

### C. Separate RAG Service (`RAG/`)
- Independent Git repository (`meghla` branch) running FastAPI (`RAG/backend/rag/api.py`) on `127.0.0.1:8000`.
- Uses SQLite (`storage/registry.sqlite3`) for company/box metadata and ChromaDB (`storage/chroma/`, one `box-<box_id>` collection per company) with `gemini-embedding-2` (768-dim).

---

## 3. Recorded Architectural Decisions

1. **SIP + RAG Separation over HTTP:** RAG runs as an independent FastAPI process (`127.0.0.1:8000`), and VoiceNest queries it via `backend/rag_client.py` rather than importing ChromaDB/LangChain into VoiceNest.
2. **Server-Side Company Binding:** `SipLiveBridge` binds `company_id` from backend config (`RAG_COMPANY_ID`) rather than letting Gemini supply `company_id` as a tool parameter, preventing cross-tenant access.
3. **Backend-Owned Call Termination:** Gemini only signals `end_call`; `SipLiveBridge._wait_and_hangup()` waits for `RTPSession.is_playing()` to drain before `VoiceNestSIPApp._on_bridge_hangup()` sends SIP `BYE`.
4. **`requests` via `asyncio.to_thread()`:** Used in `backend/rag_client.py` because `requests` is present in `.venv` while `httpx`/`aiohttp` are not installed.
