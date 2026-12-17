# VoiceNest — Development & Server Startup Guide

## 1. Prerequisites
- **Python:** `3.14.4` observed in VoiceNest `.venv` and `RAG/.venv` (`RAG/backend/pyproject.toml` requires `>=3.11,<3.15`; legacy `RAG/requirements.txt` requires `3.12` in `RAG/.venv-py312`).
- **Node.js & npm:** `v22.22.1` and `npm 9.2.0` observed.
- **MiniSIPServer PBX:** External SIP server (configured at `192.168.3.210:5060` in local setup).

---

## 2. Dependency Audit

### VoiceNest Backend (`backend/requirements.txt`)
| Package | Declared | Verified Usage |
|---|---|---|
| `faster-whisper==1.2.1` | Pinned | `backend/customer_faster_whisper.py` |
| `av<17` | Upper bound | `backend/customer_gemini_transcribe.py` (PyAV compatibility) |
| `google-genai==3.6.1` | Pinned | `transcribe.py`, `gemini_llm.py`, `customer_live_voice.py`, `customer_tts.py`, `sip_live_bridge.py` |
| `python-dotenv==1.2.4` | Pinned | Loads root `.env` across backend modules |
| `fastapi`, `uvicorn[standard]`, `python-multipart` | Unpinned | `backend/stt_service.py`, `customer_recordings.py`, `customer_live_voice.py` |
| `audioop-lts` | Unpinned | `backend/sip_agent/audio_utils.py` (Python 3.13+ removed stdlib `audioop`; present in `.venv`, missing in `.venv-new`) |
| `requests` *(undeclared)* | Transitive in `.venv` | Imported directly by `backend/rag_client.py` (not yet listed in `backend/requirements.txt`) |

### Customer Frontend (`customer-frontend/package.json`)
- **Runtime:** `axios` (`^1.21.1`), `react` (`^19.3.1`), `react-dom` (`^19.3.1`).
- **Dev / Build / Lint:** `vite` (`^8.3.6`), `typescript` (`^7.0.2`), `eslint` (`^10.14.0`), `@vitejs/plugin-react` (`^6.1.2`), `@types/react` (`^19.3.0`), `@types/react-dom` (`^19.3.0`), `eslint-plugin-react-hooks` (`^7.1.1`), `eslint-plugin-react-refresh` (`^0.5.7`), `globals` (`^17.13.0`).

### RAG Service (`RAG/backend/pyproject.toml`)
- **Runtime:** `chromadb>=1.5.9,<2`, `google-genai>=3.9,<4`, `openai>=3,<4`, `anthropic>=2,<3`, `ollama>=0.6,<1`, `fastapi>=0.168,<1`, `uvicorn[standard]>=0.57`, `python-multipart`, `python-dotenv`, `pypdf>=7`, `python-docx>=1.2`, `langchain-text-splitters>=0.3`.
- **Dev/Test (`[dev]`):** `pytest>=9`, `httpx`.

---

## 3. Environment Variables (Names Only — Never Commit `.env`)

### VoiceNest Root `.env` (`speech_to_text/.env`)
```env
GEMINI_API_KEY=your_gemini_api_key
HF_TOKEN=your_huggingface_token
WHISPER_MODEL_SIZE=tiny
GEMINI_LIVE_MODEL=gemini-3.1-flash-live-preview
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
SIP_SERVER_HOST=192.168.3.210
SIP_SERVER_PORT=5060
SIP_DOMAIN=192.168.3.210
SIP_USERNAME=100
SIP_PASSWORD=your_sip_password
SIP_DISPLAY_NAME=VoiceNest AI Agent
SIP_LOCAL_HOST=0.0.0.0
SIP_LOCAL_PORT=5070
RTP_PORT_START=10000
RTP_PORT_END=10100
SIP_REGISTER_EXPIRES=120
MAX_CONCURRENT_CALLS=5
VOICENEST_COMPANY_NAME=VoiceNest
RAG_BASE_URL=http://127.0.0.1:8000
RAG_COMPANY_ID=5838eebd7c0d462e9d0877e99b5513c4
RAG_TIMEOUT_SECONDS=3.0
```
- **Frontend (`customer-frontend/.env`, optional):** `VITE_API_BASE_URL=http://localhost:8000`
- **RAG (`RAG/.env`):** `GEMINI_API_KEY=your_gemini_api_key`, optional `RAG_PORT=8000`, `RAG_STORAGE_DIR=./storage`, `RAG_TOP_K=6`, `RAG_MIN_SCORE`, `OLLAMA_HOST=http://127.0.0.1:11434`.

---

## 4. Server Startup Guide

> **Port Conflict Warning:** Both **RAG API** (`python -m rag`) and **Main VoiceNest Backend** (`uvicorn backend.stt_service:app`) default to **`127.0.0.1:8000`**. Do not run both simultaneously on port `8000`.

### Service 1: MiniSIPServer (External PBX)
1. **Purpose:** Routes SIP `REGISTER` and `INVITE` calls between callers and VoiceNest.
2. **Working directory / Command:** External Windows/Linux GUI application (`UNKNOWN` CLI command in repo).
3. **Host & Port:** `192.168.3.210:5060` (UDP).
4. **Dependencies first:** None. Start MiniSIPServer **before** VoiceNest SIP Runner.
5. **Verify:** SIP Runner logs `SIP Registered as sip:100@192.168.3.210`.

### Service 2: RAG API Server
1. **Purpose:** Serves `GET /api/health` and `POST /api/retrieve` for company knowledge retrieval.
2. **Working directory:** `/home/meghla-zaman/Documents/AI PROJECT/speech_to_text/RAG`
3. **Exact command (`RUN`):**
   ```bash
   .venv/bin/python -m rag
   ```
   *(Uses `RAG/.venv/bin/python` directly; no `source activate` required.)*
4. **Required env vars:** `GEMINI_API_KEY` (in `RAG/.env`).
5. **Default host & port:** `127.0.0.1:8000` (`RAG_PORT=8000`).
6. **Expected startup / health check:** `Uvicorn running on http://127.0.0.1:8000`; `curl http://127.0.0.1:8000/api/health` returns `{"status":"ok","boxes":1}`.
7. **Dependencies first:** None. Start **before** placing SIP+RAG calls.
8. **Stop safely:** Press `Ctrl+C` in its terminal.

### Service 3: VoiceNest SIP Runner
1. **Purpose:** Registers SIP extension `100`, answers incoming calls, and bridges RTP audio to Gemini Live + RAG + auto-hangup.
2. **Working directory:** `/home/meghla-zaman/Documents/AI PROJECT/speech_to_text`
3. **Exact command (`RUN`):**
   ```bash
   .venv/bin/python -m backend.sip_runner
   ```
   *(Uses `.venv/bin/python` directly; `.venv` contains `audioop`.)*
4. **Required env vars:** `GEMINI_API_KEY`, `SIP_*`, `RTP_*`; optional `VOICENEST_COMPANY_NAME`, `RAG_BASE_URL`, `RAG_COMPANY_ID`, `RAG_TIMEOUT_SECONDS`.
5. **Default host & port:** UDP `0.0.0.0:5070` (SIP) and UDP `10000–10100` (RTP).
6. **Expected startup output:**
   - `Starting VoiceNest SIP Runner | SIP=100@192.168.3.210:5060`
   - `SIP Registered as sip:100@192.168.3.210`
7. **Dependencies first:** MiniSIPServer (`5060`) and RAG API (`8000`, if RAG retrieval is tested).
8. **Stop safely:** Press `Ctrl+C` (triggers `VoiceNestSIPApp.shutdown()`, closes `RagClient`, sends unregister/stop).

### Service 4: Main VoiceNest Backend (Batch STT / Browser Backend)
1. **Purpose:** FastAPI HTTP service (`POST /transcribe`; `/customer/live` router unmounted).
2. **Working directory:** `/home/meghla-zaman/Documents/AI PROJECT/speech_to_text`
3. **Exact command (`FROM CONFIG`):**
   ```bash
   .venv/bin/uvicorn backend.stt_service:app --reload
   ```
4. **Required env vars:** `GEMINI_API_KEY` (plus `ALLOWED_ORIGINS`, `GEMINI_LIVE_MODEL` when `/customer/live` is mounted).
5. **Default host & port:** `127.0.0.1:8000` (Swagger UI at `http://127.0.0.1:8000/docs`).
6. **Expected startup output:** `Uvicorn running on http://127.0.0.1:8000`.
7. **Dependencies first:** Stop RAG API if port `8000` is in use (or pass `--port 8001` and set `VITE_API_BASE_URL`).
8. **Stop safely:** Press `Ctrl+C`.

### Service 5: Customer Frontend
1. **Purpose:** React + Vite SPA (`/` batch workspace and `/customer-live-test` live voice UI).
2. **Working directory:** `/home/meghla-zaman/Documents/AI PROJECT/speech_to_text/customer-frontend`
3. **Exact command (`FROM CONFIG`):**
   ```bash
   npm run dev
   ```
   *(Node/npm only; no Python venv required.)*
4. **Required env vars:** Optional `VITE_API_BASE_URL` (defaults to `http://localhost:8000`).
5. **Default host & port:** `http://localhost:5173`.
6. **Expected startup output:** Vite dev server URL `http://localhost:5173/`.
7. **Dependencies first:** Main VoiceNest Backend (`8000`).
8. **Stop safely:** Press `Ctrl+C`.

---

## 5. Simultaneous Terminals, Startup Order & Testing Workflows

### Workflow A: SIP Call with RAG
Run **3 components simultaneously**:
1. **MiniSIPServer** (`192.168.3.210:5060`) — start first.
2. **Terminal 1 (RAG API, `:8000`):** `cd RAG && .venv/bin/python -m rag` (`RUN`). Verify `curl http://127.0.0.1:8000/api/health`.
3. **Terminal 2 (SIP Runner, `:5070`):** `cd speech_to_text && .venv/bin/python -m backend.sip_runner` (`RUN`). Verify `SIP Registered as sip:100@192.168.3.210`.
4. **Test:** Call extension `100` from a softphone → hear English greeting → ask a question about the `DNS` box (`alice_in_wonderland.md`) → say `"No, that's all"` or `"Goodbye"` to test farewell + SIP `BYE`.

### Workflow B: Browser Live Voice
Run **2 components simultaneously** (stop RAG if it occupies port `8000`):
1. **Terminal 1 (Main Backend, `:8000`):** `.venv/bin/uvicorn backend.stt_service:app --reload` (`FROM CONFIG`).
2. **Terminal 2 (Frontend, `:5173`):** `npm --prefix customer-frontend run dev` (`FROM CONFIG`).
3. **Test:** Open `http://localhost:5173/customer-live-test` (`PARTIAL`: `customer_live_voice_router` must first be mounted in `backend/stt_service.py`).

---

## 6. Test Commands & Engineering Conventions
- **RAG Offline Suite (`RUN`):** `cd RAG && .venv/bin/pytest backend` (`49 passed, 2 deselected`).
- **RAG Live Suite (`FROM CONFIG`):** `cd RAG && .venv/bin/pytest backend -m live`.
- **Frontend Lint / Build (`FROM CONFIG`):** `npm --prefix customer-frontend run lint` and `npm --prefix customer-frontend run build`.
- **SIP Unit Tests:** `backend/sip_live_bridge.py` and `backend/rag_client.py` have no dedicated `pytest` file yet (verified via inline unit scripts in `.venv` on 2026-12-15).
- **Conventions:** Python `snake_case`, TypeScript `camelCase`/PascalCase components, `feature/*` branches for new work (`main` and `tawsifDev` kept untouched).
