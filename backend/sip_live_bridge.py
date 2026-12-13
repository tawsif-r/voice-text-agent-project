"""SIP-to-Gemini-Live audio bridge.

Connects an active RTPSession (8 kHz G.711 PCMU/PCMA -> 8 kHz PCM16) from
SIP-Agent_Answer to the existing VoiceNest Gemini Live pipeline (16 kHz PCM16
input, 24 kHz PCM16 output), preserving all browser WebSocket functionality.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from typing import Any

from google import genai
from google.genai import types

from backend.app_logger import log_exception, write_log
from backend.customer_live_voice import LIVE_MODEL, _get_transcription_text
from sip_agent.audio_utils import resample_pcm16
from sip_agent.rtp_session import RTPSession

logger = logging.getLogger(__name__)

SIP_INPUT_SAMPLE_RATE = 8000
GEMINI_INPUT_SAMPLE_RATE = 16000
GEMINI_OUTPUT_SAMPLE_RATE = 24000


def build_voicenest_live_config() -> types.LiveConnectConfig:
    """Build the VoiceNest Gemini Live configuration matching the browser agent."""
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],  # type: ignore[arg-type]
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        system_instruction=(
            "You are VoiceNest, a helpful customer service voice assistant. "
            "Speak naturally, clearly, and concisely. "
            "Understand the customer's request before responding. "
            "Never invent order details or business policies. "
            "Ask a short clarification question when necessary. "
            "For this initial MVP, communicate in English."
        ),
    )


class SipLiveBridge:
    """Bridges a single SIP RTPSession with a Gemini Live session."""

    def __init__(
        self,
        call_id: str,
        caller_uri: str,
        rtp_session: RTPSession,
        api_key: str | None = None,
        model: str = LIVE_MODEL,
    ) -> None:
        self.call_id = call_id
        self.caller_uri = caller_uri
        self.rtp = rtp_session
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        self.model = model
        self.request_id = str(uuid.uuid4())

        self._running = False
        self._started_at = 0.0
        self._audio_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=100)
        self._in_resample_state: tuple | None = None
        self._out_resample_state: tuple | None = None
        self._session_task: asyncio.Task[None] | None = None

        self._audio_packets_in = 0
        self._audio_chunks_out = 0

    async def start(self) -> None:
        """Start the Gemini Live bridge for this SIP call."""
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured.")

        self._running = True
        self._started_at = time.perf_counter()
        self.rtp.on_audio_frame = self._on_rtp_audio
        self._session_task = asyncio.create_task(
            self._run_session(),
            name=f"sip_live_{self.call_id}",
        )

    async def stop(self) -> None:
        """Stop the Gemini Live bridge and detach RTP callbacks."""
        self._running = False
        self.rtp.on_audio_frame = None
        if self._session_task and not self._session_task.done():
            self._session_task.cancel()
            try:
                await self._session_task
            except asyncio.CancelledError:
                pass
        self._session_task = None

    async def _on_rtp_audio(self, _ulaw_8k: bytes, pcm16_8k: bytes) -> None:
        """Receive 8 kHz PCM16 from RTP, resample to 16 kHz, and enqueue."""
        if not self._running or not pcm16_8k:
            return

        pcm16_16k, self._in_resample_state = resample_pcm16(
            pcm16_8k,
            SIP_INPUT_SAMPLE_RATE,
            GEMINI_INPUT_SAMPLE_RATE,
            self._in_resample_state,
        )
        if not pcm16_16k:
            return

        if self._audio_queue.full():
            try:
                self._audio_queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            self._audio_queue.put_nowait(pcm16_16k)
        except asyncio.QueueFull:
            pass

    async def _run_session(self) -> None:
        """Connect to Gemini Live and run bidirectional audio tasks."""
        client: genai.Client | None = None
        send_task: asyncio.Task[None] | None = None
        recv_task: asyncio.Task[None] | None = None

        try:
            client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(api_version="v1beta"),
            )
            config = build_voicenest_live_config()

            async with client.aio.live.connect(
                model=self.model,
                config=config,
            ) as session:
                write_log(
                    event="sip_live_connected",
                    request_id=self.request_id,
                    call_id=self.call_id,
                    caller_uri=self.caller_uri,
                    model=self.model,
                )
                logger.info(
                    "SIP call %s connected to Gemini Live (%s)",
                    self.call_id,
                    self.model,
                )

                send_task = asyncio.create_task(
                    self._send_audio_loop(session),
                    name=f"sip_send_{self.call_id}",
                )
                recv_task = asyncio.create_task(
                    self._receive_gemini_loop(session),
                    name=f"sip_recv_{self.call_id}",
                )

                done, pending = await asyncio.wait(
                    {send_task, recv_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )

                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)

                for task in done:
                    if not task.cancelled():
                        exc = task.exception()
                        if exc is not None:
                            raise exc

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log_exception(
                event="sip_live_failed",
                error=exc,
                request_id=self.request_id,
                call_id=self.call_id,
            )
            logger.exception("SIP Gemini Live error on call %s: %s", self.call_id, exc)
        finally:
            self._running = False
            for task in (send_task, recv_task):
                if task and not task.done():
                    task.cancel()
            if client is not None:
                try:
                    await client.aio.aclose()
                except Exception as cleanup_err:
                    log_exception(
                        event="sip_live_cleanup_failed",
                        error=cleanup_err,
                        request_id=self.request_id,
                        call_id=self.call_id,
                    )

            duration_ms = round((time.perf_counter() - self._started_at) * 1000)
            write_log(
                event="sip_live_disconnected",
                request_id=self.request_id,
                call_id=self.call_id,
                duration_ms=duration_ms,
                audio_packets_in=self._audio_packets_in,
                audio_chunks_out=self._audio_chunks_out,
            )

    async def _send_audio_loop(self, session: Any) -> None:
        """Forward queued 16 kHz PCM16 caller audio to Gemini Live."""
        while self._running:
            pcm16_16k = await self._audio_queue.get()
            self._audio_packets_in += 1
            await session.send_realtime_input(
                audio=types.Blob(
                    data=pcm16_16k,
                    mime_type="audio/pcm;rate=16000",
                )
            )

    async def _receive_gemini_loop(self, session: Any) -> None:
        """Receive Gemini Live audio/events and stream 8 kHz PCM16 to RTP."""
        while self._running:
            async for message in session.receive():
                if not self._running:
                    return

                content = message.server_content
                if content is None:
                    continue

                if getattr(content, "interrupted", False):
                    dropped = self.rtp.clear_outbound()
                    logger.debug(
                        "SIP call %s barge-in: cleared %d RTP frames",
                        self.call_id,
                        dropped,
                    )

                input_text = _get_transcription_text(
                    getattr(content, "input_transcription", None)
                )
                if input_text:
                    write_log(
                        event="sip_live_input_transcription",
                        request_id=self.request_id,
                        call_id=self.call_id,
                        text=input_text,
                    )

                output_text = _get_transcription_text(
                    getattr(content, "output_transcription", None)
                )
                if output_text:
                    write_log(
                        event="sip_live_output_transcription",
                        request_id=self.request_id,
                        call_id=self.call_id,
                        text=output_text,
                    )

                model_turn = getattr(content, "model_turn", None)
                if model_turn is None:
                    continue

                for part in model_turn.parts or []:
                    inline_data = getattr(part, "inline_data", None)
                    if inline_data is None or not inline_data.data:
                        continue

                    pcm_8k, self._out_resample_state = resample_pcm16(
                        inline_data.data,
                        GEMINI_OUTPUT_SAMPLE_RATE,
                        SIP_INPUT_SAMPLE_RATE,
                        self._out_resample_state,
                    )
                    if pcm_8k:
                        self._audio_chunks_out += 1
                        self.rtp.enqueue_pcm16_8k(pcm_8k)
