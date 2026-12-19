"""Standalone SIP runner for the VoiceNest AI Voice Agent.

Registers with MiniSIPServer using SIPClient from SIP-Agent_Answer and routes
incoming call RTP audio through SipLiveBridge to the existing Gemini Live
voice pipeline. Run from the speech_to_text root:

    python -m backend.sip_runner
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
from pathlib import Path

from dotenv import load_dotenv

# Ensure backend/ is on sys.path so unmodified sip_agent/* internal imports resolve.
BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(PROJECT_ROOT / ".env")

from backend.orchestration import (
    ActionRegistry,
    ContextManager,
    InputGateway,
    IntentResolver,
    PolicyEngine,
)
from backend.rag_client import RagClient
from backend.sip_live_bridge import DEFAULT_RAG_COMPANY_ID, SipLiveBridge  # noqa: E402
from sip_agent.sip_client import ActiveCall, SIPClient  # noqa: E402

logger = logging.getLogger(__name__)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw and raw.strip() else default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw and raw.strip() else default


class VoiceNestSIPApp:
    """Orchestrates SIP registration, incoming calls, and Gemini Live bridges."""

    def __init__(self) -> None:
        server_host = os.getenv("SIP_SERVER_HOST", "192.168.3.129")
        self.sip = SIPClient(
            server_host=server_host,
            server_port=_env_int("SIP_SERVER_PORT", 5060),
            domain=os.getenv("SIP_DOMAIN", server_host),
            username=os.getenv("SIP_USERNAME", "100"),
            password=os.getenv("SIP_PASSWORD", "100"),
            display_name=os.getenv("SIP_DISPLAY_NAME", "VoiceNest AI Agent"),
            local_host=os.getenv("SIP_LOCAL_HOST", "0.0.0.0"),
            local_port=_env_int("SIP_LOCAL_PORT", 5070),
            rtp_port_start=_env_int("RTP_PORT_START", 10000),
            rtp_port_end=_env_int("RTP_PORT_END", 10100),
            register_expires=_env_int("SIP_REGISTER_EXPIRES", 120),
            max_concurrent_calls=_env_int("MAX_CONCURRENT_CALLS", 5),
        )
        self.sip.on_call_started = self._on_call_started
        self.sip.on_call_ended = self._on_call_ended
        self.company_name = os.getenv("VOICENEST_COMPANY_NAME", "VoiceNest").strip() or "VoiceNest"
        self.company_id = (
            os.getenv("RAG_COMPANY_ID", DEFAULT_RAG_COMPANY_ID).strip()
            or DEFAULT_RAG_COMPANY_ID
        )
        self.rag_client = RagClient(
            base_url=os.getenv("RAG_BASE_URL", "http://127.0.0.1:8000"),
            timeout_seconds=_env_float("RAG_TIMEOUT_SECONDS", 3.0),
        )
        self.human_agent_ext = os.getenv("SIP_HUMAN_AGENT_EXT", "").strip()
        self.input_gateway = InputGateway()
        self.context_manager = ContextManager()
        self.policy_engine = PolicyEngine()
        self.intent_resolver = IntentResolver(self.context_manager)
        self.action_registry = ActionRegistry(
            self.context_manager,
            self.policy_engine,
            rag_client=self.rag_client,
            rag_company_id=self.company_id,
            human_agent_ext=self.human_agent_ext,
            on_transfer=self._transfer_call,
        )
        self._bridges: dict[str, SipLiveBridge] = {}
        self._stop_event = asyncio.Event()

    async def run(self) -> None:
        if not os.getenv("GEMINI_API_KEY"):
            logger.error("GEMINI_API_KEY is required in .env to start SIP runner.")
            return

        logger.info(
            "Starting VoiceNest SIP Runner | SIP=%s@%s:%d",
            self.sip.username,
            self.sip.server_host,
            self.sip.server_port,
        )
        await self.sip.start()
        await self._stop_event.wait()
        await self.shutdown()

    def request_stop(self) -> None:
        self._stop_event.set()

    async def shutdown(self) -> None:
        for call_id in list(self._bridges.keys()):
            await self._cleanup_bridge(call_id)
        self.rag_client.close()
        await self.sip.stop()

    async def _on_call_started(self, call: ActiveCall) -> None:
        bridge = SipLiveBridge(
            call_id=call.call_id,
            caller_uri=call.caller_uri,
            rtp_session=call.rtp_session,
            company_name=self.company_name,
            rag_client=self.rag_client,
            company_id=self.company_id,
            on_hangup=self._on_bridge_hangup,
            orchestrator=(
                self.input_gateway,
                self.context_manager,
                self.intent_resolver,
                self.action_registry,
            ),
        )
        self._bridges[call.call_id] = bridge
        try:
            await bridge.start()
        except Exception as exc:
            logger.error("Failed to start SipLiveBridge for call %s: %s", call.call_id, exc)
            await self.sip.hangup(call.call_id, reason="AI initialization error")

    async def _transfer_call(self, call_id: str, target_ext: str) -> bool:
        """Execute SIP REFER transfer and coordinate bridge/hangup state."""
        ok = await self.sip.transfer_with_result(call_id, target_ext)
        if ok:
            await self._cleanup_bridge(call_id)
        return ok

    async def _on_bridge_hangup(self, call_id: str) -> None:
        await self.sip.hangup(call_id, reason="AI farewell completed")
        await self._cleanup_bridge(call_id)

    async def _on_call_ended(self, call_id: str, _reason: str) -> None:
        await self._cleanup_bridge(call_id)

    async def _cleanup_bridge(self, call_id: str) -> None:
        bridge = self._bridges.pop(call_id, None)
        if bridge is not None:
            await bridge.stop()


async def _async_main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    )
    app = VoiceNestSIPApp()
    loop = asyncio.get_running_loop()
    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                loop.add_signal_handler(sig, app.request_stop)
            except NotImplementedError:
                signal.signal(sig, lambda *_: app.request_stop())
    await app.run()


if __name__ == "__main__":
    try:
        asyncio.run(_async_main())
    except KeyboardInterrupt:
        sys.exit(0)
