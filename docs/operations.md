# VoiceNest — Operations, Logging, Security & Troubleshooting

## 1. Operational Logging (`backend/app_logger.py`)
- **Storage:** Daily JSONL files in `backend/logs/YYYY-MM-DD.jsonl` (`Asia/Dhaka` timezone, thread-safe `_log_lock`).
- **Functions:** `write_log(event, request_id, **details)` and `log_exception(event, error, request_id, **details)`.
- **Logged events include:**
  - `audio_received`, `transcription_failed` (`backend/stt_service.py`)
  - `customer_live_connected` (`backend/customer_live_voice.py`)
  - `sip_live_connected`, `sip_live_greeting_sent`, `sip_live_greeting_failed`, `sip_rag_retrieve` (`success`, `hit_count`, `latency_ms`, `error`), `sip_farewell_requested`, `sip_hangup_cancelled`, `sip_hangup_triggered`, `sip_live_disconnected` (`backend/sip_live_bridge.py`).
- **Privacy Note:** `backend/sip_live_bridge.py` currently emits `sip_live_input_transcription` and `sip_live_output_transcription` with `text=...` to `backend/logs/`. No raw audio files or recordings are stored by `sip_live_bridge.py` or `customer_live_voice.py`.

---

## 2. Security & Deployment
- **Deployment:** Local development only (`127.0.0.1:8000` for HTTP, LAN UDP `5070`/`10000–10100` for SIP/RTP). Production deployment & monitoring: `NOT IMPLEMENTED`.
- **WebSocket Origin Check:** `backend/customer_live_voice.py` rejects `Origin` values outside `ALLOWED_ORIGINS` (close code `1008`).
- **RAG Host/Origin Check:** `RAG/backend/rag/api.py` uses `TrustedHostMiddleware` (`localhost`, `127.0.0.1`, `testserver`) and `local_origin_only`, and binds `127.0.0.1` only.
- **Secrets:** `.env` files are git-ignored and loaded server-side via `python-dotenv`; never expose `GEMINI_API_KEY`, `HF_TOKEN`, or `SIP_PASSWORD` to frontend code or logs.
- **Multi-Tenant Isolation:** `SipLiveBridge` locks `company_id` server-side from `RAG_COMPANY_ID` and never allows Gemini to choose or override `company_id`.

---

## 3. Common Startup Errors & Troubleshooting

| Symptom / Error | Cause | Resolution |
|---|---|---|
| `[Errno 98] address already in use` on port `8000` | RAG server and VoiceNest `stt_service` share port `8000`, or an older process is running | Check `ss -tlnp \| grep 8000`, stop the conflicting process, or run `stt_service` on `--port 8001` |
| `SIP REGISTER timeout to 192.168.3.210:5060` | MiniSIPServer is not running or unreachable on UDP `5060` | Start MiniSIPServer on `192.168.3.210:5060` and verify `SIP_SERVER_HOST` / firewall |
| `ModuleNotFoundError: No module named 'audioop'` | Using `.venv-new` (Python 3.14 without `audioop-lts`) | Run SIP runner with `.venv/bin/python -m backend.sip_runner` or install `audioop-lts` |
| `WS /customer/live` or `POST /customer/voice` returns `404` | Routes are not mounted in `backend/stt_service.py` | Expected in current code (`PARTIAL` status); only `POST /transcribe` is mounted |
| `RAG` returns `404` on `/api/health` | An older `rag` process started before `/api/health` was added is still bound to `:8000` | Restart `.venv/bin/python -m rag` inside `RAG/` |
| `APIError: 1000 None.` in `sip_runner` logs | Normal WebSocket close code `1000` when Gemini Live closes at call end | Benign if followed by `sip_live_disconnected` and active SIP registration |
