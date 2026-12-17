# VoiceNest — Customer Frontend (`customer-frontend/`)

> **Note:** A legacy `frontend/` directory exists with only `frontend/src/App.tsx` (no `package.json`). The active frontend is `customer-frontend/`.

---

## 1. Tech Stack & Structure
- **Stack:** React `^19.3.1`, TypeScript `^7.0.2`, Vite `^8.3.6`, Axios `^1.21.1` (`customer-frontend/package.json`).
- **Key files:**
  - `customer-frontend/src/App.tsx` — Landing page, theme toggle (`dark`/`light` via `document.documentElement.dataset.theme`), FAQ accordion, `#demo` workspace, and `/customer-live-test` route.
  - `customer-frontend/src/components/VoiceWorkspace.tsx` — Batch voice recording/upload workspace.
  - `customer-frontend/src/components/CustomerLiveVoiceWorkspace.tsx` — Real-time WebSocket voice workspace (`/customer-live-test`).
  - `customer-frontend/src/components/CustomerRecordingHistory.tsx` — Recording history component.
  - `customer-frontend/public/customer-audio-worklet.js` — `CustomerPcm16Processor` resampling mic input to 16 kHz PCM16 (`320` samples / 20 ms chunks).
  - `customer-frontend/src/customer-services/customerVoiceApi.ts` — `sendCustomerVoice()` (`POST /customer/voice`, currently unmounted on backend).
  - `customer-frontend/src/customer-services/customerLiveVoiceApi.ts` — `createCustomerLiveVoiceSocket()` (`WS /customer/live`, currently unmounted on backend).

---

## 2. User Flows
1. **Landing & Batch Workspace (`/`):** User toggles dark/light theme, navigates sections (`#features`, `#how-it-works`, `#demo`, `#faq`), and records audio in `VoiceWorkspace`.
2. **Customer Live Voice (`/customer-live-test`):** `App.tsx` renders `CustomerLiveVoiceWorkspace`, which opens `WS /customer/live`, registers `customer-audio-worklet.js`, streams 16 kHz PCM16 binary frames, and plays returned binary audio while displaying `input_transcription` / `output_transcription` and stopping playback on `interrupted`. *(Requires mounting `customer_live_voice_router` in `backend/stt_service.py` to connect.)*

---

## 3. UI Design, Typography & Styling Conventions
- Detailed CSS variables (`--bg`, `--surface`, `--accent`, etc.), dark/light theme overrides (`:root[data-theme="light"]`), and global font stack (`Inter, system-ui, sans-serif`) are documented in [docs/customer-frontend/css-styling-guide.md](customer-frontend/css-styling-guide.md).
- Component styles live alongside components (`VoiceWorkspace.css`, `CustomerLiveVoiceWorkspace.css`, `CustomerRecordingHistory.css`).
