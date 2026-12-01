import os
import base64
from functools import lru_cache

from dotenv import load_dotenv
from google import genai

from backend.app_logger import write_log

load_dotenv()

MODEL = "gemini-3.8-flash-tts"
DEFAULT_VOICE = "Kore"


@lru_cache(maxsize=1)
def get_tts_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing.")

    return genai.Client(
        api_key=api_key,
        http_options={"api_version": "v1beta"}
    )


def generate_customer_speech(
    text: str,
    request_id: str = None,
    voice: str = DEFAULT_VOICE,
    style: str = "Speak naturally and clearly"
) -> bytes:

    if not text or not text.strip():
        raise ValueError("TTS text cannot be empty.")

    client = get_tts_client()

    interaction = client.interactions.create(
        model=MODEL,
        input=[{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": text,
                "annotations": [{
                    "type": "speech_metadata",
                    "style": style
                }]
            }]
        }],
        response_format={"type": "audio"},
        generation_config={
            "speech_config": [
                {"voice": voice}
            ]
        }
    )

    audio_data = interaction.output_audio

    if not audio_data or not audio_data.data:
        raise RuntimeError("Gemini TTS returned no audio.")

    audio_bytes = base64.b64decode(audio_data.data)

    write_log(
        event="customer_tts_success",
        request_id=request_id,
        model=MODEL,
        voice=voice,
        text_length=len(text),
        audio_size_bytes=len(audio_bytes)
    )

    return audio_bytes
