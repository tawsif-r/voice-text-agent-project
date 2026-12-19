"""Unified input gateway for DTMF, voice intents, and future input channels."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class InputEvent:
    """Normalized input event from any channel (dtmf, voice, etc.)."""

    source: str  # e.g. "dtmf", "voice"
    value: str
    call_id: str
    confidence: float = 1.0
    params: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.monotonic)


class InputGateway:
    """Normalizes and debounces incoming DTMF and voice-intent events."""

    def __init__(self, dtmf_debounce_seconds: float = 0.35) -> None:
        self.dtmf_debounce_seconds = dtmf_debounce_seconds
        self._last_dtmf: dict[str, tuple[str, float]] = {}

    def accept_dtmf(self, call_id: str, digit: str, now: float | None = None) -> InputEvent | None:
        """Accept a DTMF digit unless it is an immediate duplicate bounce."""
        clean = digit.strip()
        if not clean:
            return None
        ts = time.monotonic() if now is None else now
        prev = self._last_dtmf.get(call_id)
        if prev is not None and prev[0] == clean and (ts - prev[1]) < self.dtmf_debounce_seconds:
            return None
        self._last_dtmf[call_id] = (clean, ts)
        return InputEvent(source="dtmf", value=clean, call_id=call_id, confidence=1.0, timestamp=ts)

    def accept_voice_intent(
        self,
        call_id: str,
        intent: str,
        *,
        confidence: float = 1.0,
        params: dict[str, Any] | None = None,
    ) -> InputEvent:
        """Wrap a structured voice intent from Gemini Live into an InputEvent."""
        return InputEvent(
            source="voice",
            value=intent.strip(),
            call_id=call_id,
            confidence=confidence,
            params=dict(params or {}),
        )

    def clear_call(self, call_id: str) -> None:
        self._last_dtmf.pop(call_id, None)
