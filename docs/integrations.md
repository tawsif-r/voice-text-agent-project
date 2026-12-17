# VoiceNest — Integrations (Gemini Live, SIP, RTP, RAG)

## 1. Gemini Live (`google-genai==3.6.1`)
- **Purpose:** Real-time bidirectional voice understanding, transcription, and audio response generation.
- **Configuration:** `GEMINI_API_KEY`, `GEMINI_LIVE_MODEL` (default `gemini-3.1-flash-live-preview`).
- **Used by:**
  - `backend/customer_live_voice.py` (`router`, browser WebSocket — `PARTIAL` wiring in `stt_service.py`).
  - `backend/sip_live_bridge.py` (`SipLiveBridge`, SIP calls — `IMPLEMENTED`, `LIVE VERIFIED` 2026-12-15 for greeting, interruption, and two-way conversation).
- **Failure behavior:** Exceptions are logged via `backend/app_logger.py` (`log_exception`); greeting send failures do not mark `_greeted = True` and do not crash the call.

---

## 2. SIP & RTP (`backend/sip_runner.py`, `backend/sip_agent/`)
- **Purpose:** Registers extension `100` with MiniSIPServer, answers incoming `INVITE` calls, bridges 8 kHz G.711 RTP audio to `SipLiveBridge`, and sends `BYE` after AI farewell playback drains.
- **Configuration (env vars):** `SIP_SERVER_HOST`, `SIP_SERVER_PORT` (`5060`), `SIP_DOMAIN`, `SIP_USERNAME` (`100`), `SIP_PASSWORD`, `SIP_DISPLAY_NAME`, `SIP_LOCAL_HOST`, `SIP_LOCAL_PORT` (`5070`), `RTP_PORT_START` (`10000`), `RTP_PORT_END` (`10100`), `SIP_REGISTER_EXPIRES` (`120`), `MAX_CONCURRENT_CALLS` (`5`), `VOICENEST_COMPANY_NAME` (default `VoiceNest`).
- **Status:**
  - SIP registration, incoming call answer, AI English greeting, interruption, and two-way conversation: `IMPLEMENTED`, `LIVE VERIFIED` (2026-12-15).
  - AI farewell + automatic `BYE` (`end_call` tool → `_wait_and_hangup()` → `SIPClient.hangup()`): `IMPLEMENTED`, `TESTS PASSED` (mocked, 2026-12-15; `NOT LIVE VERIFIED`).
  - Multi-company DID routing & IVR/DTMF: `NOT IMPLEMENTED`.

### Incoming SIP Call + RAG + Auto-Hangup Sequence

*(Mermaid diagram — unchecked: `mmdc` CLI is not installed in this environment.)*

```mermaid
sequenceDiagram
    participant Caller as SIP Caller
    participant PBX as MiniSIPServer (:5060)
    participant SIP as SIPClient / VoiceNestSIPApp (:5070)
    participant Bridge as SipLiveBridge
    participant Gemini as Gemini Live API
    participant RAG as RAG API (:8000)

    Caller->>PBX: Call ext 100
    PBX->>SIP: SIP INVITE (SDP PCMU/PCMA)
    SIP-->>PBX: 100 Trying -> 180 Ringing -> 200 OK
    SIP->>Bridge: start(company_name, rag_client, company_id, on_hangup)
    Bridge->>Gemini: live.connect(tools=[search_company_knowledge, end_call])
    Bridge->>Gemini: _send_initial_greeting()
    Gemini-->>Bridge: Greeting audio (24kHz PCM)
    Bridge-->>Caller: RTP audio (8kHz PCMU/PCMA)

    Caller->>Bridge: RTP question (8kHz -> 16kHz PCM)
    Bridge->>Gemini: send_realtime_input(audio)
    Gemini-->>Bridge: tool_call: search_company_knowledge(query)
    Bridge->>RAG: POST /api/retrieve {company_id, query, top_k: 3}
    RAG-->>Bridge: {success, context, sources, scores}
    Bridge->>Gemini: send_tool_response(context)
    Gemini-->>Bridge: Grounded audio answer
    Bridge-->>Caller: RTP audio

    Caller->>Bridge: "No, that's all"
    Gemini-->>Bridge: tool_call: end_call
    Bridge->>Gemini: send_tool_response(farewell_pending)
    Gemini-->>Bridge: Farewell audio + turn_complete
    Bridge->>Bridge: Wait for RTPSession.is_playing() == False
    Bridge->>SIP: on_hangup(call_id) -> SIP BYE
```

---

## 3. RAG Service Integration (`backend/rag_client.py` → `RAG/`)
- **Purpose:** Retrieves approved company knowledge for incoming SIP calls without coupling VoiceNest to ChromaDB/LangChain.
- **Configuration (env vars):** `RAG_BASE_URL` (default `http://127.0.0.1:8000`), `RAG_COMPANY_ID` (default `5838eebd7c0d462e9d0877e99b5513c4`), `RAG_TIMEOUT_SECONDS` (default `3.0`).
- **Data flow:** `SipLiveBridge._handle_tool_call()` calls `RagClient.retrieve()` (`requests.Session` via `asyncio.to_thread()`).
- **Failure & cancellation behavior:**
  - Timeouts, connection errors, and non-200 HTTP responses return `RetrievalResult(success=False, ...)` and send `{"found": false, "message": "Knowledge base is temporarily unavailable."}` to Gemini so the call continues.
  - `tool_call_cancellation` or caller barge-in cancels in-flight retrieval tasks via `_cancel_pending_tools()`.
- **Testing status:** `RagClient` and `SipLiveBridge` tool handling passed mocked unit tests (2026-12-15). `RagClient.retrieve()` also passed live HTTP calls against `http://127.0.0.1:8000` (2026-12-15). Full live SIP call with RAG tool calling is `NOT LIVE VERIFIED`.

### RAG Retrieval Sequence

*(Mermaid diagram — unchecked: `mmdc` CLI is not installed in this environment.)*

```mermaid
sequenceDiagram
    participant Bridge as SipLiveBridge
    participant Client as RagClient (requests + to_thread)
    participant API as RAG FastAPI (127.0.0.1:8000)
    participant Store as ChromaDB (box-<company_id>)

    Bridge->>Client: retrieve(company_id, query, "en", 3)
    Client->>API: POST /api/retrieve (timeout 3.0s)
    API->>Store: pipeline.retrieve() cosine query
    Store-->>API: Top-k Hits (text, filename, score)
    API-->>Client: 200 {success, context, sources, scores}
    Client-->>Bridge: RetrievalResult (latency_ms recorded)
```

---

## 4. Other Integrations
- **MCP (Model Context Protocol):** `NOT IMPLEMENTED` in VoiceNest.
