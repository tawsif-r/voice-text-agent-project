"""Unit tests for SIP/RTP audio buffering, packet loss, DTMF isolation, and greeting sync."""

from __future__ import annotations

import asyncio
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
for p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from sip_agent.rtp_session import RTP_PT_PCMU, RTPSession, SAMPLES_PER_FRAME  # noqa: E402
from backend.sip_live_bridge import SipLiveBridge  # noqa: E402


def _make_rtp_packet(pt: int, seq: int, ts: int, payload: bytes, marker: bool = False) -> bytes:
    b0 = 0x80
    b1 = (0x80 if marker else 0x00) | (pt & 0x7F)
    return struct.pack("!BBHII", b0, b1, seq & 0xFFFF, ts & 0xFFFFFFFF, 0x12345678) + payload


class TestRTPSessionAudio(unittest.TestCase):
    def test_residual_codec_buffering_avoids_mid_stream_silence(self) -> None:
        rtp = RTPSession("127.0.0.1", 20000, "127.0.0.1", 20002, payload_type=RTP_PT_PCMU)
        # 100 bytes + 100 bytes = 200 bytes -> 1 full 160-byte frame, 40 bytes buffered
        rtp._enqueue_codec_bytes(b"\x10" * 100)
        self.assertEqual(len(rtp._outbound_frames), 0)
        rtp._enqueue_codec_bytes(b"\x20" * 100)
        self.assertEqual(len(rtp._outbound_frames), 1)
        self.assertEqual(rtp._outbound_frames[0], b"\x10" * 100 + b"\x20" * 60)

        # flush_outbound pads only the final 40-byte remainder
        rtp.flush_outbound()
        self.assertEqual(len(rtp._outbound_frames), 2)
        self.assertEqual(rtp._outbound_frames[1], b"\x20" * 40 + b"\xff" * (SAMPLES_PER_FRAME - 40))

    def test_clear_outbound_clears_frames_and_remainder(self) -> None:
        rtp = RTPSession("127.0.0.1", 20000, "127.0.0.1", 20002)
        rtp._enqueue_codec_bytes(b"\x10" * 200)
        dropped = rtp.clear_outbound()
        self.assertEqual(dropped, 1)
        self.assertEqual(len(rtp._outbound_frames), 0)
        self.assertEqual(rtp._outbound_remainder, b"")

    def test_packet_loss_sequence_gap_detection(self) -> None:
        rtp = RTPSession("127.0.0.1", 20000, "127.0.0.1", 20002, payload_type=RTP_PT_PCMU)
        audio = b"\xff" * SAMPLES_PER_FRAME
        rtp._on_datagram(_make_rtp_packet(RTP_PT_PCMU, 10, 160, audio), ("127.0.0.1", 20002))
        rtp._on_datagram(_make_rtp_packet(RTP_PT_PCMU, 11, 320, audio), ("127.0.0.1", 20002))
        # Skip seq 12 and 13 -> 2 lost packets
        rtp._on_datagram(_make_rtp_packet(RTP_PT_PCMU, 14, 640, audio), ("127.0.0.1", 20002))
        stats = rtp.stats()
        self.assertEqual(stats["rx_packets"], 3)
        self.assertEqual(stats["rx_lost_packets"], 2)

    def test_dtmf_isolated_from_audio_frames(self) -> None:
        async def _run() -> None:
            rtp = RTPSession("127.0.0.1", 20000, "127.0.0.1", 20002, dtmf_payload_type=101)
            digits: list[str] = []
            audio_calls: list[bytes] = []

            async def on_dtmf(d: str) -> None:
                digits.append(d)

            async def on_audio(_u: bytes, pcm: bytes) -> None:
                audio_calls.append(pcm)

            rtp.on_dtmf = on_dtmf
            rtp.on_audio_frame = on_audio

            # RFC 4733 event=1 (digit '1'), end_bit=1 (0x80)
            dtmf_payload = bytes([1, 0x80, 0x00, 0xA0])
            rtp._on_datagram(_make_rtp_packet(101, 1, 999, dtmf_payload), ("127.0.0.1", 20002))
            # Duplicate end-bit packet with same timestamp should be ignored
            rtp._on_datagram(_make_rtp_packet(101, 2, 999, dtmf_payload), ("127.0.0.1", 20002))
            await asyncio.sleep(0.02)

            self.assertEqual(digits, ["1"])
            self.assertEqual(audio_calls, [])

        asyncio.run(_run())


class TestGreetingSync(unittest.TestCase):
    def test_send_audio_waits_for_greeting_ready(self) -> None:
        async def _run() -> None:
            rtp = MagicMock()
            bridge = SipLiveBridge("call-1", "sip:101@test", rtp, api_key="test-key")
            bridge._running = True
            await bridge._audio_queue.put(b"\x00\x01" * 160)

            session = MagicMock()
            session.send_realtime_input = AsyncMock()
            session.send_client_content = AsyncMock()

            send_task = asyncio.create_task(bridge._send_audio_loop(session))
            await asyncio.sleep(0.02)
            # Audio must NOT be forwarded before greeting is sent
            session.send_realtime_input.assert_not_called()

            await bridge._send_initial_greeting(session)
            await asyncio.sleep(0.02)
            session.send_realtime_input.assert_called_once()

            bridge._running = False
            send_task.cancel()
            try:
                await send_task
            except asyncio.CancelledError:
                pass

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
