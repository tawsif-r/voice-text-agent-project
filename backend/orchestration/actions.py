"""Extensible Action Registry and validated action handlers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from backend.orchestration.context_manager import CallContext, ContextManager, MenuState, TransferStatus
from backend.orchestration.intent_resolver import ActionRequest
from backend.orchestration.policy_engine import ActionResult, PolicyEngine

ActionHandler = Callable[[CallContext, ActionRequest], Awaitable[ActionResult]]


class ActionRegistry:
    """Strategy/Registry pattern for validated action execution."""

    def __init__(
        self,
        context_manager: ContextManager,
        policy_engine: PolicyEngine,
        *,
        rag_client: Any = None,
        rag_company_id: str = "",
        human_agent_ext: str = "",
        on_transfer: Callable[[str, str], Awaitable[bool]] | None = None,
    ) -> None:
        self.context_manager = context_manager
        self.policy_engine = policy_engine
        self.rag_client = rag_client
        self.rag_company_id = rag_company_id
        self.human_agent_ext = human_agent_ext.strip()
        self.on_transfer = on_transfer
        self._handlers: dict[str, ActionHandler] = {}
        self._register_defaults()

    def register(self, name: str, handler: ActionHandler) -> None:
        self._handlers[name] = handler

    @property
    def registered_actions(self) -> set[str]:
        return set(self._handlers.keys())

    def _register_defaults(self) -> None:
        self.register("human_transfer", self._handle_human_transfer)
        self.register("language_switch", self._handle_language_switch)
        self.register("open_language_menu", self._handle_open_language_menu)
        self.register("open_service_menu", self._handle_open_service_menu)
        self.register("order_status", self._handle_order_status)
        self.register("delivery_information", self._handle_delivery_information)
        self.register("repeat_menu", self._handle_repeat_menu)
        self.register("previous_menu", self._handle_previous_menu)
        self.register("end_call", self._handle_end_call)

    async def execute(self, call_id: str, req: ActionRequest) -> ActionResult:
        ctx = self.context_manager.get_or_create(call_id)
        ctx.touch()

        rejection = self.policy_engine.validate(ctx, req, self.registered_actions)
        if rejection is not None:
            return rejection

        ctx.pending_action = req.action
        ctx.current_operation = req.action
        try:
            handler = self._handlers[req.action]
            result = await handler(ctx, req)
            if result.ok:
                ctx.executed_keys.add(req.idempotency_key)
            return result
        finally:
            ctx.pending_action = None

    async def _handle_human_transfer(self, ctx: CallContext, req: ActionRequest) -> ActionResult:
        if not self.human_agent_ext:
            if req.source == "voice":
                return ActionResult(
                    ok=True,
                    action="human_transfer",
                    status="prompt_dtmf",
                    message_en=(
                        "If you would like to speak with a human agent, please press 0 on your keypad "
                        "and I will forward your call."
                    ),
                    message_bn=(
                        "আপনি যদি হিউম্যান এজেন্টের সাথে কথা বলতে চান, অনুগ্রহ করে আপনার কিপ্যাডে ০ চাপুন, "
                        "আমি আপনার কলটি ফরওয়ার্ড করব।"
                    ),
                )
            return ActionResult(
                ok=False,
                action="human_transfer",
                status="failed",
                message_en="Human agent transfer is not configured right now.",
                message_bn="এই মুহূর্তে হিউম্যান এজেন্ট ট্রান্সফার কনফিগার করা নেই।",
            )
        ctx.transfer_status = TransferStatus.REQUESTED
        if self.on_transfer is not None:
            ctx.transfer_status = TransferStatus.IN_PROGRESS
            ok = await self.on_transfer(ctx.call_id, self.human_agent_ext)
            if not ok:
                ctx.transfer_status = TransferStatus.FAILED
                return ActionResult(
                    ok=False,
                    action="human_transfer",
                    status="failed",
                    message_en="Sorry, I could not transfer your call right now. Please try again shortly.",
                    message_bn="দুঃখিত, এই মুহূর্তে কলটি ট্রান্সফার করা যায়নি। অনুগ্রহ করে কিছুক্ষণ পর আবার চেষ্টা করুন।",
                )
        ctx.transition(MenuState.TRANSFERRING)
        ctx.transfer_status = TransferStatus.COMPLETED
        return ActionResult(
            ok=True,
            action="human_transfer",
            status="executed",
            message_en="Connecting you to a human agent now. Please hold.",
            message_bn="আপনাকে এখন একজন হিউম্যান এজেন্টের সাথে সংযুক্ত করা হচ্ছে। অনুগ্রহ করে অপেক্ষা করুন।",
            transfer_target=self.human_agent_ext,
        )

    async def _handle_language_switch(self, ctx: CallContext, req: ActionRequest) -> ActionResult:
        lang = str(req.params["language"]).strip().lower()
        ctx.language = lang
        if ctx.state == MenuState.LANGUAGE_MENU:
            ctx.transition(MenuState.MAIN_MENU)
        return ActionResult(
            ok=True,
            action="language_switch",
            status="executed",
            message_en="Language switched to English.",
            message_bn="ভাষা বাংলায় পরিবর্তন করা হয়েছে।",
            data={"language": lang},
        )

    async def _handle_open_language_menu(self, ctx: CallContext, _req: ActionRequest) -> ActionResult:
        ctx.transition(MenuState.LANGUAGE_MENU)
        prompt = ctx.menu_prompt()
        return ActionResult(
            ok=True,
            action="open_language_menu",
            status="executed",
            message_en=prompt,
            message_bn=prompt,
        )

    async def _handle_open_service_menu(self, ctx: CallContext, _req: ActionRequest) -> ActionResult:
        ctx.transition(MenuState.SERVICE_MENU)
        prompt = ctx.menu_prompt()
        return ActionResult(
            ok=True,
            action="open_service_menu",
            status="executed",
            message_en=prompt,
            message_bn=prompt,
        )

    async def _handle_order_status(self, ctx: CallContext, req: ActionRequest) -> ActionResult:
        order_id = str(req.params.get("order_id", "")).strip()
        if not order_id:
            return ActionResult(
                ok=True,
                action="order_status",
                status="executed",
                message_en=(
                    "To check your specific order status, please provide your order ID or let me transfer you to an agent."
                ),
                message_bn=(
                    "আপনার অর্ডারের অবস্থা জানতে অনুগ্রহ করে অর্ডার আইডি বলুন অথবা এজেন্টের সাথে কথা বলতে ০ চাপুন।"
                ),
                data={"needs_order_id": True},
            )
        return ActionResult(
            ok=True,
            action="order_status",
            status="executed",
            message_en=f"Order status lookup for {order_id} is not connected to ERP yet. Press 0 to speak to an agent.",
            message_bn=f"অর্ডার {order_id}-এর লাইভ স্ট্যাটাস এখনো ERP-তে যুক্ত নয়। এজেন্টের সাথে কথা বলতে ০ চাপুন।",
            data={"order_id": order_id},
        )

    async def _handle_delivery_information(self, ctx: CallContext, _req: ActionRequest) -> ActionResult:
        if self.rag_client is not None and self.rag_company_id:
            res = await self.rag_client.retrieve(
                company_id=self.rag_company_id,
                query="Domestic delivery timelines same city inter-city Bangladesh",
                language=ctx.language,
                top_k=2,
            )
            if res.success and res.context.strip():
                return ActionResult(
                    ok=True,
                    action="delivery_information",
                    status="executed",
                    message_en=res.context,
                    message_bn=res.context,
                    data={"sources": res.sources, "latency_ms": res.latency_ms},
                )
        return ActionResult(
            ok=True,
            action="delivery_information",
            status="executed",
            message_en="Delivery details are currently unavailable. Please ask a human agent by pressing 0.",
            message_bn="ডেলিভারি তথ্য এই মুহূর্তে পাওয়া যাচ্ছে না। এজেন্টের সাথে কথা বলতে ০ চাপুন।",
        )

    async def _handle_repeat_menu(self, ctx: CallContext, _req: ActionRequest) -> ActionResult:
        prompt = ctx.menu_prompt()
        return ActionResult(
            ok=True,
            action="repeat_menu",
            status="executed",
            message_en=prompt,
            message_bn=prompt,
        )

    async def _handle_previous_menu(self, ctx: CallContext, _req: ActionRequest) -> ActionResult:
        ctx.go_back()
        prompt = ctx.menu_prompt()
        return ActionResult(
            ok=True,
            action="previous_menu",
            status="executed",
            message_en=prompt,
            message_bn=prompt,
        )

    async def _handle_end_call(self, ctx: CallContext, _req: ActionRequest) -> ActionResult:
        ctx.transition(MenuState.ENDED)
        return ActionResult(
            ok=True,
            action="end_call",
            status="executed",
            message_en="Thank you for calling. Goodbye!",
            message_bn="কল করার জন্য ধন্যবাদ। ভালো থাকবেন!",
            should_hangup=True,
        )
