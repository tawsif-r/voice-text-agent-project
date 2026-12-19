"""Policy validation, state permissions, and idempotency enforcement."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.orchestration.context_manager import CallContext, MenuState, TransferStatus
from backend.orchestration.intent_resolver import ActionRequest


@dataclass(frozen=True)
class ActionResult:
    ok: bool
    action: str
    status: str  # "executed", "rejected", "duplicate", "clarify", "failed"
    message_en: str
    message_bn: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    should_hangup: bool = False
    transfer_target: str | None = None

    def message(self, language: str) -> str:
        if language == "bn" and self.message_bn:
            return self.message_bn
        return self.message_en


ALLOWED_STATES: dict[str, set[MenuState]] = {
    "human_transfer": {MenuState.MAIN_MENU, MenuState.LANGUAGE_MENU, MenuState.SERVICE_MENU},
    "language_switch": {MenuState.MAIN_MENU, MenuState.LANGUAGE_MENU, MenuState.SERVICE_MENU},
    "open_language_menu": {MenuState.MAIN_MENU, MenuState.SERVICE_MENU},
    "open_service_menu": {MenuState.MAIN_MENU, MenuState.LANGUAGE_MENU},
    "order_status": {MenuState.MAIN_MENU, MenuState.SERVICE_MENU},
    "delivery_information": {MenuState.MAIN_MENU, MenuState.SERVICE_MENU},
    "repeat_menu": {MenuState.MAIN_MENU, MenuState.LANGUAGE_MENU, MenuState.SERVICE_MENU},
    "previous_menu": {MenuState.MAIN_MENU, MenuState.LANGUAGE_MENU, MenuState.SERVICE_MENU},
    "end_call": {MenuState.MAIN_MENU, MenuState.LANGUAGE_MENU, MenuState.SERVICE_MENU},
}


class PolicyEngine:
    """Validates ActionRequests against session state, parameters, and idempotency."""

    def validate(self, ctx: CallContext, req: ActionRequest, registered_actions: set[str]) -> ActionResult | None:
        if req.action not in registered_actions:
            return ActionResult(
                ok=False,
                action=req.action,
                status="rejected",
                message_en="That action is not supported.",
                message_bn="এই অনুরোধটি সমর্থিত নয়।",
            )

        if req.idempotency_key in ctx.executed_keys:
            return ActionResult(
                ok=False,
                action=req.action,
                status="duplicate",
                message_en="That request is already being processed.",
                message_bn="এই অনুরোধটি ইতিমধ্যে প্রক্রিয়াধীন রয়েছে।",
            )

        allowed = ALLOWED_STATES.get(req.action, set())
        if ctx.state not in allowed:
            return ActionResult(
                ok=False,
                action=req.action,
                status="rejected",
                message_en="That action is not available in the current call state.",
                message_bn="বর্তমান অবস্থায় এই অপশনটি ব্যবহার করা যাচ্ছে না।",
            )

        if req.action == "human_transfer" and ctx.transfer_status != TransferStatus.NONE:
            return ActionResult(
                ok=False,
                action=req.action,
                status="duplicate",
                message_en="A transfer to a human agent is already in progress.",
                message_bn="হিউম্যান এজেন্টের কাছে ট্রান্সফার ইতিমধ্যে চলছে।",
            )

        if req.action == "language_switch":
            lang = str(req.params.get("language", "")).strip().lower()
            if lang not in ("en", "bn"):
                return ActionResult(
                    ok=False,
                    action=req.action,
                    status="clarify",
                    message_en="Which language would you like: English or Bangla?",
                    message_bn="আপনি কোন ভাষা চান: বাংলা নাকি ইংরেজি?",
                )

        return None
