"""Unit tests for VoiceNest Intelligent Action Orchestration (Tasks 2-6)."""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
for p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from backend.orchestration import (  # noqa: E402
    ActionRegistry,
    ContextManager,
    InputGateway,
    IntentResolver,
    MenuState,
    PolicyEngine,
    TransferStatus,
)
from backend.rag_client import RetrievalResult  # noqa: E402


class TestOrchestrationPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.gateway = InputGateway(dtmf_debounce_seconds=0.35)
        self.ctx_mgr = ContextManager(idle_timeout_seconds=45.0)
        self.resolver = IntentResolver(self.ctx_mgr, min_confidence=0.65)
        self.policy = PolicyEngine()
        self.rag = MagicMock()
        self.rag.retrieve = AsyncMock(
            return_value=RetrievalResult(
                success=True,
                context="Same-city delivery within 5 days; inter-city within 10 days.",
                sources=["customer_care.md"],
                scores=[0.88],
                latency_ms=12.4,
            )
        )
        self.transfer_mock = AsyncMock(return_value=True)
        self.registry = ActionRegistry(
            self.ctx_mgr,
            self.policy,
            rag_client=self.rag,
            rag_company_id="5838eebd7c0d462e9d0877e99b5513c4",
            human_agent_ext="101",
            on_transfer=self.transfer_mock,
        )

    def test_context_dependent_dtmf_and_language_switch(self) -> None:
        async def _run() -> None:
            cid = "call-dtmf-1"
            # Main menu: 1 -> open_language_menu
            ev1 = self.gateway.accept_dtmf(cid, "1", now=1.0)
            assert ev1 is not None
            out1 = self.resolver.resolve(ev1, idempotency_key="k1")
            assert out1.request is not None
            res1 = await self.registry.execute(cid, out1.request)
            self.assertTrue(res1.ok)
            self.assertEqual(self.ctx_mgr.get_or_create(cid).state, MenuState.LANGUAGE_MENU)

            # Language menu: 0 -> switch to Bangla (returns to main_menu)
            ev2 = self.gateway.accept_dtmf(cid, "0", now=2.0)
            assert ev2 is not None
            out2 = self.resolver.resolve(ev2, idempotency_key="k2")
            assert out2.request is not None
            res2 = await self.registry.execute(cid, out2.request)
            self.assertTrue(res2.ok)
            ctx = self.ctx_mgr.get_or_create(cid)
            self.assertEqual(ctx.language, "bn")
            self.assertEqual(ctx.state, MenuState.MAIN_MENU)

            # Main menu: 2 -> service_menu, then 1 -> delivery_information (same digit '1'!)
            ev3 = self.gateway.accept_dtmf(cid, "2", now=3.0)
            assert ev3 is not None
            res3 = await self.registry.execute(cid, self.resolver.resolve(ev3, idempotency_key="k3").request)  # type: ignore[arg-type]
            self.assertEqual(ctx.state, MenuState.SERVICE_MENU)

            ev4 = self.gateway.accept_dtmf(cid, "1", now=4.0)
            assert ev4 is not None
            res4 = await self.registry.execute(cid, self.resolver.resolve(ev4, idempotency_key="k4").request)  # type: ignore[arg-type]
            self.assertTrue(res4.ok)
            self.assertEqual(res4.action, "delivery_information")
            self.assertIn("5 days", res4.message("bn"))

            # Previous menu (*) goes back to MAIN_MENU
            ev5 = self.gateway.accept_dtmf(cid, "*", now=5.0)
            assert ev5 is not None
            res5 = await self.registry.execute(cid, self.resolver.resolve(ev5, idempotency_key="k5").request)  # type: ignore[arg-type]
            self.assertTrue(res5.ok)
            self.assertEqual(ctx.state, MenuState.MAIN_MENU)

        asyncio.run(_run())

    def test_duplicate_dtmf_debounce_and_idempotency(self) -> None:
        async def _run() -> None:
            cid = "call-dup"
            self.assertIsNotNone(self.gateway.accept_dtmf(cid, "9", now=10.0))
            # Within 0.35s debounce window -> dropped
            self.assertIsNone(self.gateway.accept_dtmf(cid, "9", now=10.1))

            ev = self.gateway.accept_dtmf(cid, "9", now=11.0)
            assert ev is not None
            req = self.resolver.resolve(ev, idempotency_key="fixed-key").request
            assert req is not None
            first = await self.registry.execute(cid, req)
            second = await self.registry.execute(cid, req)
            self.assertTrue(first.ok)
            self.assertFalse(second.ok)
            self.assertEqual(second.status, "duplicate")

        asyncio.run(_run())

    def test_voice_intent_and_ambiguous_clarification(self) -> None:
        async def _run() -> None:
            cid = "call-voice"
            ambiguous = self.gateway.accept_voice_intent(cid, "check_order", confidence=0.40)
            out_amb = self.resolver.resolve(ambiguous)
            self.assertIsNone(out_amb.request)
            self.assertTrue(out_amb.needs_clarification)

            clear = self.gateway.accept_voice_intent(
                cid, "order_status", confidence=0.92, params={"order_id": "ORD-123"}
            )
            out_clear = self.resolver.resolve(clear)
            assert out_clear.request is not None
            res = await self.registry.execute(cid, out_clear.request)
            self.assertTrue(res.ok)
            self.assertEqual(res.data["order_id"], "ORD-123")

        asyncio.run(_run())

    def test_human_transfer_success_duplicate_and_failure(self) -> None:
        async def _run() -> None:
            cid = "call-xfer-ok"
            ev = self.gateway.accept_dtmf(cid, "0", now=1.0)
            assert ev is not None
            req = self.resolver.resolve(ev, idempotency_key="x1").request
            assert req is not None
            res = await self.registry.execute(cid, req)
            self.assertTrue(res.ok)
            self.assertEqual(res.transfer_target, "101")
            self.transfer_mock.assert_awaited_once_with(cid, "101")
            self.assertEqual(self.ctx_mgr.get_or_create(cid).transfer_status, TransferStatus.COMPLETED)

            # Duplicate transfer blocked by policy
            ev2 = self.gateway.accept_voice_intent(cid, "human_transfer", confidence=0.99)
            req2 = self.resolver.resolve(ev2, idempotency_key="x2").request
            assert req2 is not None
            res2 = await self.registry.execute(cid, req2)
            self.assertFalse(res2.ok)
            self.assertEqual(res2.status, "rejected")

            # Failure path
            cid_fail = "call-xfer-fail"
            self.transfer_mock.return_value = False
            ev_f = self.gateway.accept_dtmf(cid_fail, "0", now=1.0)
            assert ev_f is not None
            res_f = await self.registry.execute(cid_fail, self.resolver.resolve(ev_f, idempotency_key="xf").request)  # type: ignore[arg-type]
            self.assertFalse(res_f.ok)
            self.assertEqual(res_f.status, "failed")
            self.assertEqual(self.ctx_mgr.get_or_create(cid_fail).transfer_status, TransferStatus.FAILED)

            # Unconfigured extension + voice request -> guides caller to press 0
            unconfigured = ActionRegistry(self.ctx_mgr, self.policy, human_agent_ext="")
            ev_v = self.gateway.accept_voice_intent("call-no-ext", "human_transfer", confidence=0.95)
            req_v = self.resolver.resolve(ev_v, idempotency_key="xv").request
            assert req_v is not None
            res_v = await unconfigured.execute("call-no-ext", req_v)
            self.assertTrue(res_v.ok)
            self.assertEqual(res_v.status, "prompt_dtmf")
            self.assertIn("press 0", res_v.message("en"))

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
