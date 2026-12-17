# VoiceNest — Implementation Status & Limitations

This document records the verified status of VoiceNest (`speech_to_text/`) and its companion RAG service (`RAG/`).

## 1. Feature Status Matrix

| Feature | Status | Evidence | Source Files & Symbols |
|---|---|---|---|
| Batch Speech-to-Text (`POST /transcribe`) | `IMPLEMENTED` | `CODE READ` | `backend/stt_service.py` (`app`, `transcribe`), `backend/transcribe.py` (`transcribe_audio`) |
| Structured JSONL operational logging | `IMPLEMENTED` | `CODE READ`, `LIVE VERIFIED` (2026-12-15) | `backend/app_logger.py` (`write_log`, `log_exception`) |
| Browser Live Voice WebSocket (`/customer/live`) | `PARTIAL` | `CODE READ` | `backend/customer_live_voice.py` (`router`, `customer_live_voice`); imported in `backend/stt_service.py` (`customer_live_voice_router`) but not mounted with `app.include_router(...)` (reason `UNKNOWN`) |
| Customer Batch Voice (`POST /customer/voice`) | `PARTIAL` | `CODE READ` | `customer-frontend/src/customer-services/customerVoiceApi.ts` (`sendCustomerVoice`); backend helpers exist (`customer_faster_whisper.py`, `gemini_llm.py`, `customer_tts.py`) but route is absent from `backend/stt_service.py` (reason `UNKNOWN`) |
| Recording history (`/recordings`) | `PARTIAL` | `CODE READ` | `backend/customer_recordings.py` (`router`); import commented out in `backend/stt_service.py` |
| Customer React + Vite frontend (`customer-frontend/`) | `IMPLEMENTED` | `CODE READ` | `customer-frontend/src/App.tsx`, `VoiceWorkspace.tsx`, `CustomerLiveVoiceWorkspace.tsx`, `public/customer-audio-worklet.js` |
| Legacy frontend stub (`frontend/`) | `PARTIAL` | `CODE READ` | `frontend/src/App.tsx` (no `package.json`) |
| SIP UA registration & incoming calls | `IMPLEMENTED` | `CODE READ`, `LIVE VERIFIED` (2026-12-15) | `backend/sip_runner.py` (`VoiceNestSIPApp`), `backend/sip_agent/sip_client.py` (`SIPClient`, `ActiveCall`) |
| RTP audio session & G.711 conversion | `IMPLEMENTED` | `CODE READ`, `LIVE VERIFIED` (2026-12-15) | `backend/sip_agent/rtp_session.py` (`RTPSession`), `backend/sip_agent/audio_utils.py` (`resample_pcm16`) |
| SIP AI-initiated English greeting | `IMPLEMENTED` | `CODE READ`, `TESTS PASSED` (2026-12-15), `LIVE VERIFIED` (2026-12-15) | `backend/sip_live_bridge.py` (`SipLiveBridge._send_initial_greeting`), `backend/sip_runner.py` |
| SIP caller interruption & two-way conversation | `IMPLEMENTED` | `CODE READ`, `LIVE VERIFIED` (2026-12-15, user-confirmed) | `backend/sip_live_bridge.py` (`SipLiveBridge._receive_gemini_loop`, `RTPSession.clear_outbound`) |
| SIP + RAG retrieval (`search_company_knowledge`) | `IMPLEMENTED` | `CODE READ`, `TESTS PASSED` (mocked, 2026-12-15) | `backend/rag_client.py` (`RagClient`, `RetrievalResult`), `backend/sip_live_bridge.py` (`_handle_tool_call`, `_cancel_pending_tools`) |
| SIP AI farewell & auto `BYE` hangup (`end_call`) | `IMPLEMENTED` | `CODE READ`, `TESTS PASSED` (mocked, 2026-12-15) | `backend/sip_live_bridge.py` (`_wait_and_hangup`, `_cancel_pending_hangup`), `backend/sip_runner.py` (`_on_bridge_hangup`) |
| Separate RAG FastAPI service (`RAG/`) | `IMPLEMENTED` | `CODE READ`, `TESTS PASSED` (49 passed, 2026-12-15), `LIVE VERIFIED` (`/api/health`, `/api/retrieve`, 2026-12-15) | `RAG/backend/rag/api.py` (`create_app`, `health`, `retrieve_context`), `store.py` (`VectorStore`), `registry.py` (`Registry`) |
| Multi-company DID routing | `NOT IMPLEMENTED` | `CODE READ` | `backend/sip_runner.py` uses fixed `RAG_COMPANY_ID`; `ActiveCall.remote_to` exists in `sip_client.py` |
| IVR / DTMF company selection | `NOT IMPLEMENTED` | `CODE READ` | `RTPSession` parses `dtmf_payload_type`, no IVR menu exists |
| Real-time customer order/delivery APIs | `PLANNED` | `CODE READ` | [PLAN.md](../PLAN.md) (Phase 5) |
| Bangla / mixed-language RAG & routing | `PLANNED` | `CODE READ` | [PLAN.md](../PLAN.md) (Phases 2, 6, 8); current SIP PoC is English-only |
| Application database (VoiceNest) | `NOT IMPLEMENTED` | `CODE READ` | VoiceNest stores JSONL logs only (`backend/app_logger.py`); SQLite/ChromaDB belong to `RAG/` |
| MCP integration in VoiceNest | `NOT IMPLEMENTED` | `CODE READ` | No MCP server/client code in `backend/` or `customer-frontend/` |

---

## 2. Known Limitations

1. **Unmounted Browser Routes (`backend/stt_service.py`):** `customer_live_voice_router` and `POST /customer/voice` are not mounted in `stt_service.py`, so `customer-frontend` live/batch voice calls will fail unless mounted.
2. **SIP + RAG & Hangup Live Call Testing:** Stage B (RAG tool calls) and Stage C (AI farewell + SIP `BYE`) passed mocked unit tests on 2026-12-15, but end-to-end live SIP call verification is pending.
3. **Transcript Logging in SIP Bridge:** `backend/sip_live_bridge.py` writes `sip_live_input_transcription` and `sip_live_output_transcription` (`text=...`) to `backend/logs/YYYY-MM-DD.jsonl`, whereas `backend/customer_live_voice.py` does not log transcript text.
4. **Port 8000 Sharing:** Both `RAG` (`python -m rag`) and `backend.stt_service` default to `127.0.0.1:8000`.
5. **Single Fixed Company in SIP PoC:** `backend/sip_runner.py` binds all incoming SIP calls to `RAG_COMPANY_ID` (default `5838eebd7c0d462e9d0877e99b5513c4`).
6. **Target Users / Production SLA:** `UNKNOWN` (not specified in repository).

---

## 3. Stated Plans

- [PLAN.md](../PLAN.md) defines an 8-phase roadmap for VoiceNest + RAG: Phase 1 (RAG setup), Phase 2 (architecture & latency benchmarking), Phase 3 (business KB prep), Phase 4 (RAG-to-agent), Phase 5 (real-time customer APIs), Phase 6 (question routing), Phase 7 (call service integration), and Phase 8 (end-to-end voice testing & benchmarking).
