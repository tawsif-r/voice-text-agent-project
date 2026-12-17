# VoiceNest (`speech_to_text`)

VoiceNest is a voice AI system combining a FastAPI backend (`backend/`), a React + TypeScript + Vite customer frontend (`customer-frontend/`), a SIP + RTP voice bridge (`backend/sip_runner.py`, `backend/sip_live_bridge.py`), and integration with a separate Retrieval-Augmented Generation (RAG) FastAPI service (`RAG/`).

> **Note:** Legacy documentation files (`docs/architecture.md`, `docs/api.md`, `docs/setup_guide.md`, `docs/app_logger.md`, `docs/next-step-voice-app.md`) are preserved untouched. Refer to the **Documentation Index** below for verified current documentation.

---

## 1. Verified Capabilities

- **Batch Speech-to-Text (`POST /transcribe`):** `IMPLEMENTED` (`CODE READ`) — FastAPI endpoint in `backend/stt_service.py` using `backend/transcribe.py` (Gemini STT).
- **SIP Registration & Incoming Calls:** `IMPLEMENTED` (`CODE READ`, `LIVE VERIFIED` 2026-12-15) — `backend/sip_runner.py` registers extension `100` with MiniSIPServer and bridges RTP audio to Gemini Live.
- **SIP AI-Initiated English Greeting, Interruption & Two-Way Conversation:** `IMPLEMENTED` (`CODE READ`, `TESTS PASSED` 2026-12-15, `LIVE VERIFIED` 2026-12-15).
- **SIP + RAG Knowledge Retrieval (`search_company_knowledge`):** `IMPLEMENTED` (`CODE READ`, `TESTS PASSED` mocked 2026-12-15; live end-to-end SIP+RAG call `NOT LIVE VERIFIED`).
- **SIP AI Farewell & Auto `BYE` Hangup (`end_call`):** `IMPLEMENTED` (`CODE READ`, `TESTS PASSED` mocked 2026-12-15; live end-to-end hangup `NOT LIVE VERIFIED`).
- **Browser Live Voice (`/customer/live`) & Customer Batch Voice (`/customer/voice`):** `PARTIAL` (`CODE READ`) — UI (`customer-frontend/`) and backend router (`backend/customer_live_voice.py`) exist, but `customer_live_voice_router` and `POST /customer/voice` are not currently mounted in `backend/stt_service.py` (reason `UNKNOWN`).
- **Standalone RAG Service (`RAG/`):** `IMPLEMENTED` (`CODE READ`, `TESTS PASSED` 49 passed 2026-12-15, `LIVE VERIFIED` `/api/health` and `/api/retrieve` 2026-12-15).

---

## 2. Technology Stack

- **Backend:** Python `3.14.4`, FastAPI, Uvicorn, `google-genai==3.6.1`, `faster-whisper==1.2.1`, `av<17`, `python-dotenv==1.2.4`, `audioop-lts`, `requests` (transitive in `.venv`).
- **Frontend (`customer-frontend/`):** React `^19.3.1`, TypeScript `^7.0.2`, Vite `^8.3.6`, Axios `^1.21.1` (Node `v22.22.1`, npm `9.2.0`).
- **SIP / RTP:** Custom UDP SIP UA + G.711 PCMU/PCMA RTP session (`backend/sip_agent/`), MiniSIPServer PBX.
- **RAG (`RAG/`):** Separate FastAPI + ChromaDB + SQLite service (`RAG/backend/rag/`), Gemini embeddings (`gemini-embedding-2`).

---

## 3. High-Level Architecture

VoiceNest separates three workflows:
1. **Browser Voice (`customer-frontend/` → `backend/stt_service.py`):** Batch STT (`POST /transcribe`) and WebSocket live voice (`WS /customer/live`, currently unmounted in `stt_service.py`).
2. **SIP Voice (`MiniSIPServer` ↔ `backend/sip_runner.py` ↔ `backend/sip_live_bridge.py` ↔ `Gemini Live`):** 8 kHz G.711 RTP resampled to 16 kHz / 24 kHz PCM16.
3. **RAG Retrieval (`backend/rag_client.py` → `http://127.0.0.1:8000/api/retrieve`):** Independent FastAPI service queried by `SipLiveBridge` via Gemini Live function calling.

See [docs/current-architecture.md](docs/current-architecture.md) for diagrams and component details.

---

## 4. Repository Structure

```text
speech_to_text/
├── backend/
│   ├── stt_service.py               # FastAPI app (POST /transcribe)
│   ├── customer_live_voice.py       # WebSocket /customer/live router (unmounted in stt_service.py)
│   ├── customer_faster_whisper.py   # Faster-Whisper STT helper
│   ├── customer_gemini_transcribe.py# Gemini audio transcription helper
│   ├── customer_recordings.py       # Recording history router (commented out in stt_service.py)
│   ├── customer_tts.py              # Gemini TTS helper
│   ├── gemini_llm.py / llm.py       # Gemini / Hugging Face LLM helpers
│   ├── transcribe.py                # Core Gemini STT helper
│   ├── app_logger.py                # JSONL logger (backend/logs/YYYY-MM-DD.jsonl)
│   ├── rag_client.py                # Async HTTP client for RAG API
│   ├── sip_runner.py                # SIP runner entrypoint (python -m backend.sip_runner)
│   ├── sip_live_bridge.py           # SIP RTP <-> Gemini Live + RAG + hangup bridge
│   ├── sip_agent/                   # SIP UA, RTP session, G.711 audio utils
│   └── requirements.txt             # Backend Python dependencies
├── customer-frontend/               # Active React + TypeScript + Vite UI
├── frontend/                        # Legacy UI stub (no package.json)
├── docs/                            # Project documentation
├── samples/                         # Sample WAV audio files
├── PLAN.md                          # RAG integration roadmap
└── RAG/                             # Separate Git repo (standalone RAG FastAPI service)
```

---

## 5. Setup & Environment Configuration

1. **Backend virtual environment (`speech_to_text/.venv`):**
   - `FROM CONFIG` — `python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt` (also ensure `requests` is installed if using `rag_client.py`).
2. **Frontend dependencies (`customer-frontend/`):**
   - `FROM CONFIG` — `npm --prefix customer-frontend install`
3. **RAG virtual environment (`RAG/.venv`):**
   - `FROM CONFIG` — `cd RAG && python3 -m venv .venv && .venv/bin/pip install -e 'backend[dev]'`
4. **Environment variables:** Create `.env` in `speech_to_text/` and `RAG/` (see [docs/development.md](docs/development.md) for the full variable list and placeholders; never commit `.env`).

---

## 6. Quick Start — Server Startup & Testing

> **Port Note:** Both `RAG` (`python -m rag`) and VoiceNest's `backend.stt_service` default to port **`8000`**. Do not run both on port `8000` at the same time.

### A. SIP + RAG Voice Call Flow (3 simultaneous components)
1. **MiniSIPServer** *(external PBX, `192.168.3.210:5060`)* — Start MiniSIPServer first.
2. **RAG API Server** *(Terminal 1, `127.0.0.1:8000`)* — `RUN`:
   ```bash
   cd "/home/meghla-zaman/Documents/AI PROJECT/speech_to_text/RAG" && .venv/bin/python -m rag
   ```
   Verify: `curl http://127.0.0.1:8000/api/health` → `{"status":"ok","boxes":1}`.
3. **VoiceNest SIP Runner** *(Terminal 2, UDP `5070`)* — `RUN`:
   ```bash
   cd "/home/meghla-zaman/Documents/AI PROJECT/speech_to_text" && .venv/bin/python -m backend.sip_runner
   ```
   Expected log: `SIP Registered as sip:100@192.168.3.210`. Call extension `100` to test. Stop safely with `Ctrl+C`.

### B. Main Backend + Customer Frontend (Browser Flow)
1. **Main VoiceNest Backend** *(Terminal 1, `127.0.0.1:8000` — stop RAG first if using port `8000`)* — `FROM CONFIG`:
   ```bash
   cd "/home/meghla-zaman/Documents/AI PROJECT/speech_to_text" && .venv/bin/uvicorn backend.stt_service:app --reload
   ```
2. **Customer Frontend** *(Terminal 2, `http://localhost:5173`)* — `FROM CONFIG`:
   ```bash
   cd "/home/meghla-zaman/Documents/AI PROJECT/speech_to_text/customer-frontend" && npm run dev
   ```
   *(Note: `/customer/live` and `/customer/voice` are currently unmounted in `backend/stt_service.py`; only `POST /transcribe` is active.)*

### C. Tests
- **RAG Backend Suite** — `RUN`: `cd RAG && .venv/bin/pytest backend` (`49 passed, 2 deselected`).
- **Frontend Lint / Build** — `FROM CONFIG`: `npm --prefix customer-frontend run lint` / `npm --prefix customer-frontend run build`.

---

## 7. Known Limitations
- Browser Live Voice (`WS /customer/live`) and `POST /customer/voice` are not mounted in `backend/stt_service.py`.
- `sip_live_bridge.py` currently logs spoken input/output transcriptions to `backend/logs/YYYY-MM-DD.jsonl`.
- Live end-to-end SIP+RAG retrieval and SIP auto-hangup have unit tests only (`NOT LIVE VERIFIED`).
- Multi-company DID routing and IVR/DTMF are `NOT IMPLEMENTED` (PoC uses fixed `RAG_COMPANY_ID`).

---

## 8. Documentation Index

### Current Documentation
| Document | Contents |
|---|---|
| [docs/status.md](docs/status.md) | Implementation status matrix, evidence, limitations, and roadmap |
| [docs/current-architecture.md](docs/current-architecture.md) | System architecture, component layout, and Mermaid diagrams |
| [docs/audio-pipeline.md](docs/audio-pipeline.md) | Browser AudioWorklet, SIP/RTP resampling, barge-in, lifecycle |
| [docs/current-api.md](docs/current-api.md) | Verified REST, WebSocket, binary audio, and RAG API contracts |
| [docs/integrations.md](docs/integrations.md) | Gemini Live, MiniSIPServer/SIP, RTP, and RAG integration details |
| [docs/frontend.md](docs/frontend.md) | `customer-frontend/` structure, flows, and CSS conventions |
| [docs/development.md](docs/development.md) | Full Server Startup Guide, env vars, dependencies, and testing |
| [docs/operations.md](docs/operations.md) | Logging, security, privacy, and troubleshooting |
| [docs/app_logger.md](docs/app_logger.md) | JSONL operational logger design (`backend/app_logger.py`) |
| [docs/customer-frontend/css-styling-guide.md](docs/customer-frontend/css-styling-guide.md) | Global CSS design system, theme variables, and typography |

### Project Plans & Component READMEs
- [PLAN.md](PLAN.md) — 8-phase VoiceNest + RAG integration roadmap
- [customer-frontend/README.md](customer-frontend/README.md) — Vite + React frontend template README
- [RAG/README.md](RAG/README.md) — Separate RAG repository setup and usage guide

### Legacy Reference Docs (Preserved Untouched)
- [docs/architecture.md](docs/architecture.md), [docs/api.md](docs/api.md), [docs/setup_guide.md](docs/setup_guide.md), [docs/next-step-voice-app.md](docs/next-step-voice-app.md)
