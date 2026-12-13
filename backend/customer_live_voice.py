import asyncio
import os
import time
import uuid
import math
import struct
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, WebSocket
from fastapi.websockets import WebSocketDisconnect
from google import genai
from google.genai import types

from backend.app_logger import write_log, log_exception


# ============================================================
# ENVIRONMENT CONFIGURATION
# ============================================================

# Load the project's root .env without exposing its contents.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

router = APIRouter()


# Gemini Live model
LIVE_MODEL = os.getenv(
    "GEMINI_LIVE_MODEL",
    "gemini-3.1-flash-live-preview",
)


# Load allowed WebSocket origins from the root .env.
ALLOWED_ORIGINS = {
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
}


# Maximum accepted audio chunk size.
MAX_AUDIO_CHUNK_BYTES = 64 * 1024


# ============================================================
# TRANSCRIPTION HELPER
# ============================================================

def _get_transcription_text(transcription):

    if transcription is None:
        return None

    text = getattr(transcription, "text", None)

    if isinstance(text, str) and text.strip():
        return text.strip()

    return None


# ============================================================
# CUSTOMER LIVE VOICE WEBSOCKET
# ============================================================

@router.websocket("/customer/live")
async def customer_live_voice(websocket: WebSocket):

    request_id = str(uuid.uuid4())
    started_at = time.perf_counter()

    origin = websocket.headers.get("origin")

    # Validate browser origin.
    if origin not in ALLOWED_ORIGINS:
        await websocket.close(code=1008)
        return

    await websocket.accept()

    # Load Gemini API key.
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        await websocket.send_json({
            "type": "error",
            "message": "Voice service is not configured.",
        })

        await websocket.close(code=1011)
        return

    client = None
    audio_task = None
    response_task = None

    audio_packet_count = 0
    response_event_count = 0
    response_audio_chunks = 0

    first_response_event_logged = False

    try:

        # ====================================================
        # GEMINI CLIENT
        # ====================================================

        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                api_version="v1beta"
            ),
        )

        config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],  # type: ignore

            input_audio_transcription=(
                types.AudioTranscriptionConfig()
            ),

            output_audio_transcription=(
                types.AudioTranscriptionConfig()
            ),

            system_instruction=(
                "You are VoiceNest, a helpful customer service voice assistant. "
                "Speak naturally, clearly, and concisely. "
                "Understand the customer's request before responding. "
                "Never invent order details or business policies. "
                "Ask a short clarification question when necessary. "
                "For this initial MVP, communicate in English."
            ),
        )

        # ====================================================
        # GEMINI LIVE CONNECTION
        # ====================================================

        async with client.aio.live.connect(
            model=LIVE_MODEL,
            config=config,
        ) as session:

            write_log(
                event="customer_live_connected",
                request_id=request_id,
                model=LIVE_MODEL,
            )

            await websocket.send_json({
                "type": "connected",
                "request_id": request_id,
            })

            # =================================================
            # RECEIVE AUDIO FROM CUSTOMER BROWSER
            # =================================================

            async def receive_browser_audio():

                nonlocal audio_packet_count

                while True:

                    message = await websocket.receive()

                    if message["type"] == "websocket.disconnect":
                        return "browser_disconnected"

                    audio_chunk = message.get("bytes")

                    if not audio_chunk:
                        continue

                    # Validate audio chunk size.
                    if len(audio_chunk) > MAX_AUDIO_CHUNK_BYTES:
                        raise ValueError(
                            "Audio chunk exceeds allowed size."
                        )

                    # PCM16 requires an even number of bytes.
                    if len(audio_chunk) % 2 != 0:
                        raise ValueError(
                            "Invalid PCM16 audio chunk."
                        )

                    audio_packet_count += 1

                    # Log first received audio packet.
                    if audio_packet_count == 1:

                        write_log(
                            event="customer_live_audio_received",
                            request_id=request_id,
                            packet_bytes=len(audio_chunk),
                        )

                    # Log audio levels periodically.
                    if (
                        audio_packet_count == 1
                        or audio_packet_count % 50 == 0
                    ):

                        samples = struct.unpack(
                            f"<{len(audio_chunk) // 2}h",
                            audio_chunk,
                        )

                        peak = max(
                            abs(sample)
                            for sample in samples
                        )

                        rms = math.sqrt(
                            sum(
                                sample * sample
                                for sample in samples
                            ) / len(samples)
                        )

                        write_log(
                            event="customer_live_input_audio_level",
                            request_id=request_id,
                            packet_count=audio_packet_count,
                            sample_count=len(samples),
                            rms=round(rms / 32768, 5),
                            peak=round(peak / 32768, 5),
                        )

                    # Send PCM16 audio to Gemini Live.
                    await session.send_realtime_input(
                        audio=types.Blob(
                            data=audio_chunk,
                            mime_type="audio/pcm;rate=16000",
                        )
                    )

            # =================================================
            # RECEIVE GEMINI RESPONSE EVENTS
            # =================================================

            async def receive_gemini_events():

                nonlocal response_event_count
                nonlocal response_audio_chunks
                nonlocal first_response_event_logged

                while True:

                    async for message in session.receive():

                        response_event_count += 1

                        content = message.server_content

                        model_turn = (
                            getattr(content, "model_turn", None)
                            if content is not None
                            else None
                        )

                        parts = (
                            getattr(model_turn, "parts", None) or []
                        )

                        # Collect metadata only.
                        part_metadata = []

                        for part in parts:

                            inline_data = getattr(
                                part,
                                "inline_data",
                                None,
                            )

                            part_metadata.append({

                                "has_inline_data": (
                                    inline_data is not None
                                ),

                                "mime_type": (
                                    getattr(
                                        inline_data,
                                        "mime_type",
                                        None,
                                    )
                                    if inline_data is not None
                                    else None
                                ),

                                "byte_length": (
                                    len(inline_data.data)
                                    if inline_data is not None
                                    and inline_data.data is not None
                                    else 0
                                ),
                            })

                        # Log first Gemini response event.
                        if not first_response_event_logged:

                            first_response_event_logged = True

                            write_log(
                                event="customer_live_first_response_event",
                                request_id=request_id,
                                duration_ms=round(
                                    (
                                        time.perf_counter()
                                        - started_at
                                    ) * 1000
                                ),
                            )

                        # Log initial event metadata.
                        if response_event_count <= 20:

                            write_log(
                                event="customer_live_event_metadata",
                                request_id=request_id,

                                event_number=response_event_count,

                                setup_complete=(
                                    getattr(
                                        message,
                                        "setup_complete",
                                        None,
                                    ) is not None
                                ),

                                has_server_content=(
                                    content is not None
                                ),

                                has_tool_call=(
                                    getattr(
                                        message,
                                        "tool_call",
                                        None,
                                    ) is not None
                                ),

                                has_tool_call_cancellation=(
                                    getattr(
                                        message,
                                        "tool_call_cancellation",
                                        None,
                                    ) is not None
                                ),

                                has_go_away=(
                                    getattr(
                                        message,
                                        "go_away",
                                        None,
                                    ) is not None
                                ),

                                has_vad_signal=(
                                    getattr(
                                        message,
                                        "voice_activity_detection_signal",
                                        None,
                                    ) is not None
                                ),

                                has_voice_activity=(
                                    getattr(
                                        message,
                                        "voice_activity",
                                        None,
                                    ) is not None
                                ),

                                has_usage_metadata=(
                                    getattr(
                                        message,
                                        "usage_metadata",
                                        None,
                                    ) is not None
                                ),

                                turn_complete=(
                                    getattr(
                                        content,
                                        "turn_complete",
                                        None,
                                    )
                                    if content is not None
                                    else None
                                ),

                                generation_complete=(
                                    getattr(
                                        content,
                                        "generation_complete",
                                        None,
                                    )
                                    if content is not None
                                    else None
                                ),

                                interrupted=(
                                    getattr(
                                        content,
                                        "interrupted",
                                        None,
                                    )
                                    if content is not None
                                    else None
                                ),

                                waiting_for_input=(
                                    getattr(
                                        content,
                                        "waiting_for_input",
                                        None,
                                    )
                                    if content is not None
                                    else None
                                ),

                                turn_complete_reason=(
                                    str(
                                        getattr(
                                            content,
                                            "turn_complete_reason",
                                            None,
                                        )
                                    )
                                    if content is not None
                                    else None
                                ),

                                model_part_count=len(parts),
                                parts=part_metadata,
                            )

                        if content is None:
                            continue

                        # Handle interruption.
                        if getattr(content, "interrupted", False):

                            await websocket.send_json({
                                "type": "interrupted",
                            })

                        # Customer input transcription.
                        input_text = _get_transcription_text(
                            getattr(
                                content,
                                "input_transcription",
                                None,
                            )
                        )

                        if input_text:

                            await websocket.send_json({
                                "type": "input_transcription",
                                "text": input_text,
                            })

                        # Gemini output transcription.
                        output_text = _get_transcription_text(
                            getattr(
                                content,
                                "output_transcription",
                                None,
                            )
                        )

                        if output_text:

                            await websocket.send_json({
                                "type": "output_transcription",
                                "text": output_text,
                            })

                        model_turn = content.model_turn

                        if model_turn is None:
                            continue

                        # Send generated audio to browser.
                        for part in model_turn.parts or []:

                            inline_data = part.inline_data

                            if inline_data is None:
                                continue

                            audio_data = inline_data.data

                            if not audio_data:
                                continue

                            response_audio_chunks += 1

                            # Log first generated audio chunk.
                            if response_audio_chunks == 1:

                                write_log(
                                    event="customer_live_first_response",
                                    request_id=request_id,
                                    duration_ms=round(
                                        (
                                            time.perf_counter()
                                            - started_at
                                        ) * 1000
                                    ),
                                )

                            await websocket.send_bytes(audio_data)

            # =================================================
            # RUN BOTH TASKS CONCURRENTLY
            # =================================================

            audio_task = asyncio.create_task(
                receive_browser_audio(),
                name="customer_browser_audio",
            )

            response_task = asyncio.create_task(
                receive_gemini_events(),
                name="customer_gemini_response",
            )

            done, pending = await asyncio.wait(
                {audio_task, response_task},
                return_when=asyncio.FIRST_COMPLETED,
            )

            # =================================================
            # HANDLE COMPLETED TASKS
            # =================================================

            for task in done:

                if task.cancelled():
                    continue

                exception = task.exception()

                write_log(
                    event="customer_live_task_completed",
                    request_id=request_id,

                    task_name=task.get_name(),

                    exception_type=(
                        type(exception).__name__
                        if exception
                        else None
                    ),

                    audio_packets=audio_packet_count,
                    response_events=response_event_count,
                    response_audio_chunks=response_audio_chunks,
                )

                if exception:
                    raise exception

            # Cancel remaining tasks.
            for task in pending:
                task.cancel()

            await asyncio.gather(
                *pending,
                return_exceptions=True,
            )

    # ========================================================
    # CONNECTION AND ERROR HANDLING
    # ========================================================

    except WebSocketDisconnect:
        pass

    except asyncio.CancelledError:
        raise

    except Exception as exc:

        log_exception(
            event="customer_live_failed",
            error=exc,
            request_id=request_id,
        )

        try:

            await websocket.send_json({
                "type": "error",
                "message": (
                    "The live voice session encountered an error."
                ),
            })

        except Exception:
            pass

    # ========================================================
    # CLEANUP
    # ========================================================

    finally:

        for task in (audio_task, response_task):

            if task and not task.done():
                task.cancel()

        if client is not None:

            try:

                await client.aio.aclose()

            except Exception as cleanup_error:

                log_exception(
                    event="customer_live_cleanup_failed",
                    error=cleanup_error,
                    request_id=request_id,
                )

        write_log(
            event="customer_live_disconnected",
            request_id=request_id,

            duration_ms=round(
                (
                    time.perf_counter()
                    - started_at
                ) * 1000
            ),

            audio_packets=audio_packet_count,
            response_events=response_event_count,
            response_audio_chunks=response_audio_chunks,
        )

        try:

            await websocket.close(code=1000)

        except Exception:
            pass