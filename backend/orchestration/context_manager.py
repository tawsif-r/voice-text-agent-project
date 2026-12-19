"""Per-call Finite State Machine (FSM) and context management."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class MenuState(str, Enum):
    MAIN_MENU = "main_menu"
    LANGUAGE_MENU = "language_menu"
    SERVICE_MENU = "service_menu"
    TRANSFERRING = "transferring"
    ENDED = "ended"


class TransferStatus(str, Enum):
    NONE = "none"
    REQUESTED = "requested"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


# Context-dependent digit -> (action_name, params)
MENU_DIGIT_MAP: dict[MenuState, dict[str, tuple[str, dict[str, Any]]]] = {
    MenuState.MAIN_MENU: {
        "0": ("human_transfer", {}),
        "1": ("open_language_menu", {}),
        "2": ("open_service_menu", {}),
        "9": ("repeat_menu", {}),
        "*": ("previous_menu", {}),
    },
    MenuState.LANGUAGE_MENU: {
        "0": ("language_switch", {"language": "bn"}),
        "1": ("language_switch", {"language": "en"}),
        "9": ("repeat_menu", {}),
        "*": ("previous_menu", {}),
    },
    MenuState.SERVICE_MENU: {
        "0": ("order_status", {}),
        "1": ("delivery_information", {}),
        "9": ("repeat_menu", {}),
        "*": ("previous_menu", {}),
    },
}

MENU_PROMPTS: dict[MenuState, dict[str, str]] = {
    MenuState.MAIN_MENU: {
        "en": "Main menu: press 0 for a human agent, 1 for language selection, 2 for services, or 9 to repeat.",
        "bn": "মূল মেনু: হিউম্যান এজেন্টের জন্য ০, ভাষা পরিবর্তনের জন্য ১, সেবার জন্য ২, অথবা পুনরায় শুনতে ৯ চাপুন।",
    },
    MenuState.LANGUAGE_MENU: {
        "en": "Language menu: press 0 for Bangla, 1 for English, or star to go back.",
        "bn": "ভাষা মেনু: বাংলার জন্য ০, ইংরেজির জন্য ১, অথবা আগের মেনুতে ফিরতে স্টার চাপুন।",
    },
    MenuState.SERVICE_MENU: {
        "en": "Service menu: press 0 for order status, 1 for delivery information, or star to go back.",
        "bn": "সেবা মেনু: অর্ডার স্ট্যাটাসের জন্য ০, ডেলিভারি তথ্যের জন্য ১, অথবা আগের মেনুতে ফিরতে স্টার চাপুন।",
    },
}


@dataclass
class CallContext:
    call_id: str
    state: MenuState = MenuState.MAIN_MENU
    language: str = "en"  # "en" | "bn"
    current_operation: str | None = None
    pending_action: str | None = None
    transfer_status: TransferStatus = TransferStatus.NONE
    menu_history: list[MenuState] = field(default_factory=list)
    invalid_attempts: int = 0
    last_activity_at: float = field(default_factory=time.monotonic)
    executed_keys: set[str] = field(default_factory=set)

    def touch(self) -> None:
        self.last_activity_at = time.monotonic()

    def transition(self, new_state: MenuState) -> None:
        if new_state != self.state and self.state not in (MenuState.TRANSFERRING, MenuState.ENDED):
            self.menu_history.append(self.state)
        self.state = new_state
        self.invalid_attempts = 0
        self.touch()

    def go_back(self) -> MenuState:
        if self.menu_history:
            self.state = self.menu_history.pop()
        else:
            self.state = MenuState.MAIN_MENU
        self.invalid_attempts = 0
        self.touch()
        return self.state

    def reset(self) -> None:
        self.state = MenuState.MAIN_MENU
        self.menu_history.clear()
        self.current_operation = None
        self.pending_action = None
        self.invalid_attempts = 0
        self.touch()

    def menu_prompt(self) -> str:
        prompts = MENU_PROMPTS.get(self.state, MENU_PROMPTS[MenuState.MAIN_MENU])
        return prompts.get(self.language, prompts["en"])


class ContextManager:
    """Manages per-call CallContext lifecycles and context-dependent DTMF resolution."""

    def __init__(self, idle_timeout_seconds: float = 45.0) -> None:
        self.idle_timeout_seconds = idle_timeout_seconds
        self._contexts: dict[str, CallContext] = {}

    def get_or_create(self, call_id: str) -> CallContext:
        ctx = self._contexts.get(call_id)
        if ctx is None:
            ctx = CallContext(call_id=call_id)
            self._contexts[call_id] = ctx
        return ctx

    def get(self, call_id: str) -> CallContext | None:
        return self._contexts.get(call_id)

    def remove(self, call_id: str) -> None:
        self._contexts.pop(call_id, None)

    def resolve_dtmf(self, call_id: str, digit: str) -> tuple[str, dict[str, Any]] | None:
        ctx = self.get_or_create(call_id)
        ctx.touch()
        mapping = MENU_DIGIT_MAP.get(ctx.state, {})
        resolved = mapping.get(digit)
        if resolved is None:
            ctx.invalid_attempts += 1
            return None
        ctx.invalid_attempts = 0
        return resolved[0], dict(resolved[1])

    def is_timed_out(self, call_id: str, now: float | None = None) -> bool:
        ctx = self._contexts.get(call_id)
        if ctx is None or ctx.state in (MenuState.TRANSFERRING, MenuState.ENDED):
            return False
        ts = time.monotonic() if now is None else now
        return (ts - ctx.last_activity_at) > self.idle_timeout_seconds
