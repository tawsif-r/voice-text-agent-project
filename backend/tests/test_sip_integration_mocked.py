"""Mocked integration tests for SIP REFER transfer, RagClient retry/concurrency, bridge orchestration, and Browser Live Voice preservation."""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
for p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from backend import customer_live_voice  # noqa: E402
from backend.orchestration import (  # noqa: E402
    ActionRegistry,
    ContextManager,
    InputGateway,
    IntentResolver,
    MenuState,
    PolicyEngine,
)
from backend.rag_client import RagClient, RetrievalResult  # noqa: E402
from backend.sip_live_bridge import SipLiveBridge, build_voicenest_live_config  # noqa: E402
from sip_agent.sip_client import ActiveCall, SIPClient, parse_sip_message  # noqa: E402


class TestSIPTransferAndRagResilience(unittest.TestCase):
    def test_sip_transfer_with_result_accept_reject_timeout(self) -> None:
        async def _run() -> None:
            client = SIPClient("127.0.0.1", 5060, "127.0.0.1", "100", "100", "Agent", "127.0.0.1", 5070)
            client._send_raw = MagicMock()  # type: ignore[method-assign]
            client._calls["call-ok"] = ActiveCall(
                call_id="call-ok",
                caller_uri="sip:102@127.0.0.1",
                caller_display="Caller",
                remote_contact="sip:102@127.0.0.1:5080",
                local_tag="t1",
                remote_from="<sip:102@127.0.0.1>;tag=r1",
                remote_to="<sip:100@127.0.0.1>;tag=t1",
                remote_addr=("127.0.0.1", 5080),
                rtp_session=MagicMock(),
            )

            async def _send_202() -> None:
                await asyncio.sleep(0.01)
                msg = parse_sip_message(
                    b"SIP/2.0 202 Accepted\r\nCall-ID: call-ok\r\nCSeq: 1 REFER\r\nContent-Length: 0\r\n\r\n"
                )
                assert msg is not None
                client._handle_response(msg)

            t = asyncio.create_task(_send_202())
            self.assertTrue(await client.transfer_with_result("call-ok", "101", timeout_seconds=1.0))
            await t

            # Rejection 486
            async def _send_486() -> None:
                await asyncio.sleep(0.01)
                msg = parse_sip_message(
                    b"SIP/2.0 486 Busy Here\r\nCall-ID: call-ok\r\nCSeq: 2 REFER\r\nContent-Length: 0\r\n\r\n"
                )
                assert msg is not None
                client._handle_response(msg)

            t2 = asyncio.create_task(_send_486())
            self.assertFalse(await client.transfer_with_result("call-ok", "101", timeout_seconds=1.0))
            await t2

            # Timeout
            self.assertFalse(await client.transfer_with_result("call-ok", "101", timeout_seconds=0.02))

        asyncio.run(_run())

    def test_rag_client_retry_on_timeout_and_concurrent_retrieve(self) -> None:
        import requests

        client = RagClient("http://127.0.0.1:8000", timeout_seconds=0.5, max_retries=1)
        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = {
            "success": True,
            "context": "Refund within 7-10 working days.",
            "sources": ["customer_care.md"],
            "scores": [0.91],
        }
        sess = MagicMock()
        sess.post.side_effect = [requests.Timeout("timed out"), mock_resp, mock_resp, mock_resp]

        with patch.object(client, "_get_session", return_value=sess):
            res = asyncio.run(client.retrieve("box-1", "refund policy"))
            self.assertTrue(res.success)
            self.assertIn("7-10 working days", res.context)

            async def _concurrent() -> list[RetrievalResult]:
                return await asyncio.gather(
                    client.retrieve("box-1", "q1"),
                    client.retrieve("box-1", "q2"),
                )

            results = asyncio.run(_concurrent())
            self.assertTrue(all(r.success for r in results))

    def test_bridge_multiturn_dtmf_and_voice_action_tool(self) -> None:
        async def _run() -> None:
            gw = InputGateway()
            cm = ContextManager()
            ir = IntentResolver(cm)
            pe = PolicyEngine()
            rag = MagicMock()
            rag.retrieve = AsyncMock(
                return_value=RetrievalResult(
                    success=True,
                    context="No active discounts.",
                    sources=["customer_care.md"],
                    scores=[0.85],
                    latency_ms=8.0,
                )
            )
            ar = ActionRegistry(cm, pe, rag_client=rag, rag_company_id="box-1", human_agent_ext="101")
            rtp = MagicMock()
            bridge = SipLiveBridge(
                "call-multi",
                "sip:102@test",
                rtp,
                api_key="test-key",
                rag_client=rag,
                orchestrator=(gw, cm, ir, ar),
            )
            bridge._running = True
            session = MagicMock()
            session.send_client_content = AsyncMock()
            session.send_tool_response = AsyncMock()
            bridge._active_session = session

            # Turn 1: DTMF '1' -> language menu
            await bridge._on_dtmf_digit("1")
            self.assertEqual(cm.get_or_create("call-multi").state, MenuState.LANGUAGE_MENU)

            # Turn 2: Voice action -> switch to Bangla
            fn_lang = SimpleNamespace(
                id="tc-1",
                name="request_action",
                args={"intent": "language_switch", "language": "bn", "confidence": 0.95},
            )
            await bridge._handle_tool_call(session, fn_lang)
            self.assertEqual(cm.get_or_create("call-multi").language, "bn")

            # Turn 3: RAG knowledge tool call
            fn_rag = SimpleNamespace(
                id="tc-2",
                name="search_company_knowledge",
                args={"query": "special discounts"},
            )
            await bridge._handle_tool_call(session, fn_rag)
            rag.retrieve.assert_awaited_once()
            self.assertEqual(session.send_tool_response.call_count, 2)

        asyncio.run(_run())

    def test_browser_live_voice_preserved(self) -> None:
        self.assertTrue(hasattr(customer_live_voice, "router"))
        self.assertTrue(hasattr(customer_live_voice, "customer_live_voice"))
        routes = [getattr(r, "path", "") for r in customer_live_voice.router.routes]
        self.assertIn("/customer/live", routes)

    def test_consistent_voice_and_rag_miss_human_fallback(self) -> None:
        cfg = build_voicenest_live_config("VoiceNest", enable_orchestration=True)
        self.assertIsNotNone(cfg.speech_config)
        assert cfg.speech_config is not None
        assert cfg.speech_config.voice_config is not None
        assert cfg.speech_config.voice_config.prebuilt_voice_config is not None
        self.assertEqual(cfg.speech_config.voice_config.prebuilt_voice_config.voice_name, "Aoede")

        async def _run() -> None:
            gw, cm, ir, pe = InputGateway(), ContextManager(), IntentResolver(ContextManager()), PolicyEngine()
            ir = IntentResolver(cm)
            rag = MagicMock()
            rag.retrieve = AsyncMock(
                return_value=RetrievalResult(
                    success=True, context="", sources=[], scores=[], latency_ms=5.0
                )
            )
            ar = ActionRegistry(cm, pe, rag_client=rag, rag_company_id="box-1", human_agent_ext="")
            bridge = SipLiveBridge(
                "call-miss", "sip:102@test", MagicMock(), api_key="k", rag_client=rag, orchestrator=(gw, cm, ir, ar)
            )
            bridge._running = True
            session = MagicMock()
            session.send_tool_response = AsyncMock()
            fn_rag = SimpleNamespace(id="tc-miss", name="search_company_knowledge", args={"query": "unknown xyz"})
            await bridge._handle_tool_call(session, fn_rag)
            sent = session.send_tool_response.call_args.kwargs["function_responses"][0].response
            self.assertFalse(sent["found"])
            self.assertIn("press 0", sent["message"])

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
