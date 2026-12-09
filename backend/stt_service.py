import os
import tempfile
import time
import uuid

from fastapi import FastAPI, UploadFile, File, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from backend.transcribe import transcribe_audio
from backend.app_logger import write_log, log_exception
from backend.customer_live_voice import router as customer_live_voice_router
# rom backend.customer_recordings import router as customer_recordings_router 
import base64

from backend.customer_faster_whisper import transcribe_audio as transcribe_customer_audio
#from backend.customer_gemini_transcribe import transcribe_audio as transcribe_customer_audio
#from backend.customer_gemini_transcribe import transcribe_audio as transcribe_customer_audio
from backend.gemini_llm import generate_response
from backend.customer_tts import generate_customer_speech


app = FastAPI(title="VoiceNest STT Service")

app.include_router(customer_live_voice_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

#app.include_router(customer_recordings_router) 
@app.post("/customer/voice")
async def customer_voice(
    response: Response,
    file: UploadFile = File(...),
    language: str = None
):
    request_id = str(uuid.uuid4())
    start_time = time.perf_counter()
    audio_path = None

    try:
        audio_content = await file.read()

        if not audio_content:
            raise HTTPException(
                status_code=400,
                detail="Uploaded audio is empty."
            )

        suffix = os.path.splitext(file.filename or "")[1] or ".wav"

        response.headers["X-Request-ID"] = request_id

        write_log(
            event="customer_voice_received",
            request_id=request_id,
            filename=os.path.basename(file.filename or "unknown"),
            file_size_bytes=len(audio_content),
            language_requested=language
        )

        # Temporarily save uploaded audio for transcription.
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix
        ) as temp_audio:
            temp_audio.write(audio_content)
            audio_path = temp_audio.name

        # Step 1: Speech-to-text
        transcription = transcribe_customer_audio(
            audio_path,
            language,
            request_id=request_id
        )

        transcript = transcription["transcript"]
        detected_language = transcription["language"]
        audio_duration_seconds = transcription["audio_duration_seconds"]

        if not transcript.strip():
            return {
                "request_id": request_id,
                "transcript": "",
                "language": detected_language,
                "response": "",
                "audio_base64": None,
                "audio_mime_type": None
            }

        # Step 2: Generate AI response.
        customer_response = generate_response(
            transcript,
            request_id=request_id
        )

        # Step 3: Convert AI response to speech.
        audio_bytes = generate_customer_speech(
            customer_response,
            request_id=request_id
        )

        processing_time = round(
            time.perf_counter() - start_time,
            3
        )

        write_log(
    event="customer_voice_success",
    request_id=request_id,
    audio_duration_seconds=audio_duration_seconds,
    processing_time_seconds=processing_time
)

        return {
            "request_id": request_id,
            "transcript": transcript,
            "language": detected_language,
            "response": customer_response,
            "audio_base64": base64.b64encode(
                audio_bytes
            ).decode("ascii"),
            "audio_mime_type": "audio/wav"
        }

    except HTTPException:
        raise

    except Exception as error:
        log_exception(
            event="customer_voice_failed",
            error=error,
            request_id=request_id
        )

        raise HTTPException(
            status_code=500,
            detail=f"Customer voice processing failed. Request ID: {request_id}"
        ) from error

    finally:
        # Remove temporary audio after processing.
        if audio_path and os.path.exists(audio_path):
            try:
                os.remove(audio_path)
            except OSError:
                write_log(
                    event="temporary_file_cleanup_failed",
                    request_id=request_id
                )

@app.post("/transcribe")
async def transcribe(
    response: Response,
    file: UploadFile = File(...),
    language: str = None
):
    request_id = str(uuid.uuid4())
    start_time = time.perf_counter()

    audio_path = None

    try:
        # Read uploaded audio
        audio_content = await file.read()

        suffix = os.path.splitext(file.filename or "")[1] or ".wav"

        # Add request ID to response header
        response.headers["X-Request-ID"] = request_id

        # Log received audio metadata
        write_log(
            event="audio_received",
            request_id=request_id,
            filename=os.path.basename(file.filename or "unknown"),
            content_type=file.content_type,
            file_size_bytes=len(audio_content),
            language_requested=language
        )

        # Save audio temporarily
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix
        ) as temp_audio:
            temp_audio.write(audio_content)
            audio_path = temp_audio.name

        # Transcribe audio
        result = transcribe_audio(
            audio_path,
            language,
            request_id=request_id
        )

        return result

    except Exception as error:
        processing_time = round(
            time.perf_counter() - start_time, 3
        )

        log_exception(
            event="transcription_failed",
            error=error,
            request_id=request_id,
            processing_time_seconds=processing_time
        )

        raise HTTPException(
            status_code=500,
            detail=f"Transcription failed. Request ID: {request_id}"
        ) from error

    finally:
        if audio_path and os.path.exists(audio_path):
            try:
                os.remove(audio_path)
            except OSError:
                write_log(
                    event="temporary_file_cleanup_failed",
                    request_id=request_id,
                    audio_path=audio_path
                )