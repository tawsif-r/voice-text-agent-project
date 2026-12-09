import os
import time
from functools import lru_cache

from dotenv import load_dotenv
from faster_whisper import WhisperModel

from backend.app_logger import write_log, log_exception

load_dotenv()

MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "tiny")


@lru_cache(maxsize=1)
def get_whisper_model():
    return WhisperModel(
        MODEL_SIZE,
        device="cpu",
        compute_type="int8",
        cpu_threads=2
    )


def transcribe_audio(
    audio_path: str,
    language: str = None,  # type: ignore
    request_id: str = None # type: ignore
) -> dict:

    start_time = time.perf_counter()

    try:
        model = get_whisper_model()

        if language:
            language = language.split("-")[0].lower()

        segments, info = model.transcribe(
            audio_path,
            language=language,
            beam_size=1,
            vad_filter=True
        )

        transcript = " ".join(
            segment.text.strip()
            for segment in segments
        ).strip()

        detected_language = info.language or "unknown"

        processing_time = round(
            time.perf_counter() - start_time,
            3
        )
        write_log(
            event="customer_transcription_success",
            request_id=request_id,
            model=MODEL_SIZE,
            language=detected_language,
            processing_time_seconds=processing_time,
            transcript_empty=not bool(transcript)
        )

        return {
    "transcript": transcript,
    "language": detected_language,
    "audio_duration_seconds": round(info.duration, 2)
}
        

    except Exception as error:
        log_exception(
            event="customer_transcription_failed",
            error=error,
            request_id=request_id
        )
        raise
