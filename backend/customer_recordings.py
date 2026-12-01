import json
import logging
import uuid

from datetime import datetime
from pathlib import Path
from threading import Lock
from zoneinfo import ZoneInfo

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from backend.transcribe import transcribe_audio


router = APIRouter()

logger = logging.getLogger(__name__)

# Customer recording storage
RECORDINGS_DIR = Path(__file__).resolve().parent / "recordings"
RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

# Dedicated customer recording log
RECORD_LOG_FILE = (
    Path(__file__).resolve().parent
    / "logs"
    / "voice_record_log.jsonl"
)

RECORD_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

TIMEZONE = ZoneInfo("Asia/Dhaka")

_record_log_lock = Lock()

ALLOWED_AUDIO_EXTENSIONS = {
    ".webm",
    ".wav",
    ".mp3",
    ".mp4",
    ".m4a",
    ".ogg",
    ".flac",
    ".aac",
}

AUDIO_MEDIA_TYPES = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
}


def write_customer_record_log(**details):
    """Append customer recording metadata without changing old logs."""

    log_entry = {
        "timestamp": datetime.now(TIMEZONE).isoformat(),
        **details,
    }

    try:
        with _record_log_lock:
            with open(RECORD_LOG_FILE, "a", encoding="utf-8") as file:
                file.write(
                    json.dumps(
                        log_entry,
                        ensure_ascii=False,
                        default=str,
                    ) + "\n"
                )

        return True

    except Exception:
        logger.exception("Failed to write customer recording log.")
        return False


def read_customer_recordings():
    """Read saved recording metadata from the append-only log."""

    recordings = []

    if not RECORD_LOG_FILE.exists():
        return recordings

    with _record_log_lock:
        with open(RECORD_LOG_FILE, "r", encoding="utf-8") as file:
            for line in file:
                try:
                    entry = json.loads(line)

                    if entry.get("event") != "customer_recording_saved":
                        continue

                    recordings.append(entry)

                except (json.JSONDecodeError, AttributeError):
                    logger.warning("Skipping an invalid recording log entry.")

    recordings.sort(
        key=lambda item: item.get("timestamp", ""),
        reverse=True,
    )

    return recordings


@router.post("/recordings")
async def save_customer_recording(
    file: UploadFile = File(...),
    language: str = Form(None),
    customer_id: str = Form(None),
    duration_seconds: int = Form(0),
):
    recording_id = str(uuid.uuid4())

    customer_id = customer_id.strip() if customer_id else None
    customer_id = customer_id or None

    duration_seconds = max(0, duration_seconds)

    original_filename = Path(file.filename or "").name
    suffix = Path(original_filename).suffix.lower()

    if suffix not in ALLOWED_AUDIO_EXTENSIONS:
        suffix = ".webm"

    recording_filename = (
        f"customer_recording_{recording_id}{suffix}"
    )

    recording_path = RECORDINGS_DIR / recording_filename

    file_size = 0

    try:
        with open(recording_path, "wb") as audio_file:
            while True:
                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                audio_file.write(chunk)
                file_size += len(chunk)

        if file_size == 0:
            recording_path.unlink(missing_ok=True)

            raise HTTPException(
                status_code=400,
                detail="The uploaded recording is empty.",
            )

    except HTTPException:
        raise

    except Exception as error:
        recording_path.unlink(missing_ok=True)

        logger.exception("Customer recording storage failed.")

        raise HTTPException(
            status_code=500,
            detail="Could not save the recording.",
        ) from error

    finally:
        await file.close()

    # Transcribe the permanently stored audio
    try:
        result = transcribe_audio(
            str(recording_path),
            language,
            request_id=recording_id,
        )

        transcription_status = "success"
        transcript = result.get("transcript", "")
        detected_language = result.get("language", "unknown")
        transcription_error = None

    except Exception as error:
        logger.exception("Customer recording transcription failed.")

        transcription_status = "failed"
        transcript = ""
        detected_language = "unknown"
        transcription_error = type(error).__name__

    # Append metadata; never rewrite previous log entries
    log_saved = write_customer_record_log(
        event="customer_recording_saved",
        recording_id=recording_id,
        customer_id=customer_id,
        filename=recording_filename,
        original_filename=original_filename,
        content_type=file.content_type,
        file_size_bytes=file_size,
        duration_seconds=duration_seconds,
        transcription_status=transcription_status,
        transcript=transcript,
        language=detected_language,
        transcription_error=transcription_error,
    )

    if not log_saved:
        raise HTTPException(
            status_code=500,
            detail="Recording was saved, but its metadata could not be logged.",
        )

    return {
        "recording_id": recording_id,
        "customer_id": customer_id,
        "filename": recording_filename,
        "file_size_bytes": file_size,
        "duration_seconds": duration_seconds,
        "transcription_status": transcription_status,
        "transcript": transcript,
        "language": detected_language,
    }


@router.get("/recordings")
async def get_customer_recordings():
    """Return recording history, newest recording first."""

    return read_customer_recordings()


@router.get("/recordings/{recording_id}/audio")
async def get_customer_recording_audio(recording_id: str):
    """Return saved audio for a valid recorded UUID."""

    try:
        validated_id = str(uuid.UUID(recording_id))
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid recording ID.",
        )

    recordings = read_customer_recordings()

    matching_recording = next(
        (
            item for item in recordings
            if item.get("recording_id") == validated_id
        ),
        None,
    )

    if not matching_recording:
        raise HTTPException(
            status_code=404,
            detail="Recording not found.",
        )

    filename = matching_recording.get("filename")

    if not filename:
        raise HTTPException(
            status_code=404,
            detail="Recording file information not found.",
        )

    recording_path = (RECORDINGS_DIR / filename).resolve()

    if recording_path.parent != RECORDINGS_DIR.resolve():
        raise HTTPException(
            status_code=400,
            detail="Invalid recording file path.",
        )

    if not recording_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Audio file not found.",
        )

    media_type = AUDIO_MEDIA_TYPES.get(
        recording_path.suffix.lower(),
        "application/octet-stream",
    )

    return FileResponse(
        path=recording_path,
        media_type=media_type,
        filename=recording_path.name,
    )