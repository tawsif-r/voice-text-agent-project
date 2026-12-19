"""Intent resolver converting DTMF and Gemini voice intents into ActionRequests."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from backend.orchestration.context_manager import ContextManager
from backend.orchestration.input_gateway import InputEvent

VOICE_INTENT_ALIASES: dict[str, str] = {
    "human_transfer": "human_transfer",
    "speak_to_human": "human_transfer",
    "agent_transfer": "human_transfer",
    "language_switch": "language_switch",
    "change_language": "language_switch",
    "order_status": "order_status",
    "check_order": "order_status",
    "delivery_information": "delivery_information",
    "delivery_info": "delivery_information",
    "repeat_menu": "repeat_menu",
    "previous_menu": "previous_menu",
    "go_back": "previous_menu",
    "end_call": "end_call",
    "hangup": "end_call",
}


@dataclass(frozen=True)
class ActionRequest:
    action: str
    params: dict[str, Any] = field(default_factory=dict)
    source: str = "voice"
    confidence: float = 1.0
    idempotency_key: str = field(default_factory=lambda: uuid.uuid4().hex)


@dataclass(frozen=True)
class ResolutionOutcome:
    request: ActionRequest | None
    needs_clarification: bool = False
    invalid_input: bool = False
    message_en: str = ""
    message_bn: str = ""


class IntentResolver:
    """Resolves normalized InputEvents into structured ActionRequests."""

    def __init__(self, context_manager: ContextManager, min_confidence: float = 0.65) -> None:
        self.context_manager = context_manager
        self.min_confidence = min_confidence

    def resolve(self, event: InputEvent, *, idempotency_key: str | None = None) -> ResolutionOutcome:
        ctx = self.context_manager.get_or_create(event.call_id)

        if event.source == "dtmf":
            mapped = self.context_manager.resolve_dtmf(event.call_id, event.value)
            if mapped is None:
                return ResolutionOutcome(
                    request=None,
                    invalid_input=True,
                    message_en=f"Invalid option '{event.value}'. {ctx.menu_prompt()}",
                    message_bn=f"অবৈধ অপশন '{event.value}'। {ctx.menu_prompt()}",
                )
            action, params = mapped
            key = idempotency_key or f"dtmf:{event.call_id}:{ctx.state.value}:{event.value}:{int(event.timestamp * 2)}"
            return ResolutionOutcome(
                request=ActionRequest(
                    action=action,
                    params=params,
                    source="dtmf",
                    confidence=1.0,
                    idempotency_key=key,
                )
            )

        canonical = VOICE_INTENT_ALIASES.get(event.value.lower())
        if canonical is None or event.confidence < self.min_confidence:
            return ResolutionOutcome(
                request=None,
                needs_clarification=True,
                message_en=(
                    "Could you please clarify what you would like to do—check an order, "
                    "ask about delivery, change language, or speak to a human agent?"
                ),
                message_bn=(
                    "অনুগ্রহ করে একটু স্পষ্ট করে বলবেন—আপনি কি অর্ডার স্ট্যাটাস জানতে চান, "
                    "ডেলিভারি তথ্য চান, ভাষা পরিবর্তন করতে চান, নাকি হিউম্যান এজেন্টের সাথে কথা বলতে চান?"
                ),
            )

        key = idempotency_key or f"voice:{event.call_id}:{canonical}:{uuid.uuid4().hex[:8]}"
        return ResolutionOutcome(
            request=ActionRequest(
                action=canonical,
                params=dict(event.params),
                source=event.source,
                confidence=event.confidence,
                idempotency_key=key,
            )
        )
