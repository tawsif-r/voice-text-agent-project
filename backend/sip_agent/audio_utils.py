"""High-performance audio codec, resampling, and WAV utilities.

Uses Python's C-accelerated `audioop` module for G.711 u-law/A-law and fast
rate conversion, with zero external C-build dependencies on Windows.
"""

from __future__ import annotations

import audioop
import io
import wave


def ulaw_to_pcm16(ulaw_bytes: bytes) -> bytes:
    """Decode G.711 u-law (8-bit) to signed 16-bit linear PCM."""
    return audioop.ulaw2lin(ulaw_bytes, 2)


def pcm16_to_ulaw(pcm_bytes: bytes) -> bytes:
    """Encode signed 16-bit linear PCM to G.711 u-law (8-bit)."""
    return audioop.lin2ulaw(pcm_bytes, 2)


def alaw_to_pcm16(alaw_bytes: bytes) -> bytes:
    """Decode G.711 A-law (8-bit) to signed 16-bit linear PCM."""
    return audioop.alaw2lin(alaw_bytes, 2)


def pcm16_to_alaw(pcm_bytes: bytes) -> bytes:
    """Encode signed 16-bit linear PCM to G.711 A-law (8-bit)."""
    return audioop.lin2alaw(pcm_bytes, 2)


def ulaw_to_alaw(ulaw_bytes: bytes) -> bytes:
    """Transcode G.711 u-law directly to G.711 A-law via PCM16."""
    return audioop.lin2alaw(audioop.ulaw2lin(ulaw_bytes, 2), 2)


def alaw_to_ulaw(alaw_bytes: bytes) -> bytes:
    """Transcode G.711 A-law directly to G.711 u-law via PCM16."""
    return audioop.lin2ulaw(audioop.alaw2lin(alaw_bytes, 2), 2)


def resample_pcm16(
    pcm_bytes: bytes,
    src_rate: int,
    dst_rate: int,
    state: tuple | None = None,
) -> tuple[bytes, tuple | None]:
    """Resample mono 16-bit PCM between sample rates, preserving filter state."""
    if src_rate == dst_rate or not pcm_bytes:
        return pcm_bytes, state
    converted, new_state = audioop.ratecv(pcm_bytes, 2, 1, src_rate, dst_rate, state)
    return converted, new_state


def pcm16_rms(pcm_bytes: bytes) -> int:
    """Compute RMS energy of 16-bit linear PCM audio."""
    if not pcm_bytes:
        return 0
    return audioop.rms(pcm_bytes, 2)


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw mono 16-bit PCM bytes in a standard RIFF WAV header."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()
