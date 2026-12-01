import os
import time

import av
from dotenv import load_dotenv
from google import genai

from backend.app_logger import write_log, log_exception


load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY is missing. Check your .env file.")


client = genai.Client(
    api_key=API_KEY,
    http_options={"api_version": "v1beta"}
)

MODEL = "gemini-3.5-transcribe"


def detect_language(text: str) -> str:
    """Detect Bengali or English from transcript script."""

    bengali_count = sum(
        1 for char in text
        if "\u0980" <= char <= "\u09FF"
    )

    english_count = sum(
        1 for char in text
        if "a" <= char.lower() <= "z"
    )

    if bengali_count > english_count:
        return "bn"

    if english_count > 0:
        return "en"

    return "unknown"


def get_audio_duration(audio_path: str) -> float:
    """Get audio duration using PyAV."""

    with av.open(audio_path) as container:

        if container.duration is not None:
            return round(
                container.duration / av.time_base,
                2
            )

        for stream in container.streams:

            if stream.duration is not None:
                return round(
                    float(stream.duration * stream.time_base),
                    2
                )

    return 0.0


def transcribe_audio(
    audio_path: str,
    language: str = None,
    request_id: str = None
) -> dict:

    start_time = time.perf_counter()
    audio_file = None

    try:
        # Calculate audio duration.
        audio_duration_seconds = get_audio_duration(audio_path)

        # Upload audio to Gemini.
        audio_file = client.files.upload(
            file=audio_path
        )

        audio_input = [
            {
                "type": "audio",
                "uri": audio_file.uri,
                "mime_type": audio_file.mime_type
            }
        ]

        # Automatic language detection by default.
        generation_config = None

        if language:
            language_code = {
                "bn": "bn-BD",
                "en": "en-US"
            }.get(
                language.split("-")[0].lower(),
                language
            )

            generation_config = {
                "transcription_config": {
                    "language_codes": [language_code]
                }
            }

        # Generate transcription.
        if generation_config:

            interaction = client.interactions.create(
                model=MODEL,
                input=audio_input,
                generation_config=generation_config
            )

        else:

            interaction = client.interactions.create(
                model=MODEL,
                input=audio_input
            )

        transcript = (
            interaction.output_text or ""
        ).strip()

        detected_language = detect_language(transcript)

        processing_time = round(
            time.perf_counter() - start_time,
            3
        )

        # Metadata-only logging.
        write_log(
            event="customer_transcription_success",
            request_id=request_id,
            model=MODEL,
            language=detected_language,
            processing_time_seconds=processing_time,
            audio_duration_seconds=audio_duration_seconds,
            transcript_empty=not bool(transcript)
        )

        return {
            "transcript": transcript,
            "language": detected_language,
            "audio_duration_seconds": audio_duration_seconds
        }

    except Exception as error:

        log_exception(
            event="customer_transcription_failed",
            error=error,
            request_id=request_id
        )

        raise

    finally:

        # Delete uploaded audio from Gemini.
        if audio_file is not None:

            try:
                client.files.delete(
                    name=audio_file.name
                )

                write_log(
                    event="customer_gemini_file_cleanup_success",
                    request_id=request_id
                )

            except Exception as cleanup_error:

                log_exception(
                    event="customer_gemini_file_cleanup_failed",
                    error=cleanup_error,
                    request_id=request_id
                )
                