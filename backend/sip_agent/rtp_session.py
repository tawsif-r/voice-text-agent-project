"""High-performance asyncio RTP media session (RFC 3550 + RFC 4733 DTMF).

Supports G.711 u-law (PT 0) and A-law (PT 8) with 20ms precision pacing,
instant barge-in queue clearing, and symmetric RTP NAT traversal.
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
import socket
import struct
import sys
import time
from collections import deque
from typing import Awaitable, Callable

from sip_agent.audio_utils import (
    alaw_to_pcm16,
    pcm16_to_alaw,
    pcm16_to_ulaw,
    ulaw_to_alaw,
    ulaw_to_pcm16,
)

logger = logging.getLogger(__name__)

RTP_PT_PCMU = 0
RTP_PT_PCMA = 8
FRAME_DURATION_SEC = 0.020  # 20ms
SAMPLES_PER_FRAME = 160     # 8000 Hz * 0.020s
SILENCE_ULAW_FRAME = b"\xff" * SAMPLES_PER_FRAME

DTMF_MAP = {
    0: "0", 1: "1", 2: "2", 3: "3", 4: "4",
    5: "5", 6: "6", 7: "7", 8: "8", 9: "9",
    10: "*", 11: "#", 12: "A", 13: "B", 14: "C", 15: "D",
}


class _RTPProtocol(asyncio.DatagramProtocol):
    def __init__(self, session: RTPSession) -> None:
        self.session = session

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.session._on_datagram(data, addr)

    def error_received(self, exc: Exception) -> None:
        logger.debug("RTP socket error: %s", exc)


class RTPSession:
    """Manages bidirectional RTP audio for a single SIP call."""

    def __init__(
        self,
        local_host: str,
        local_port: int,
        remote_host: str,
        remote_port: int,
        payload_type: int = RTP_PT_PCMU,
        dtmf_payload_type: int = 101,
    ) -> None:
        self.local_host = local_host
        self.local_port = local_port
        self.remote_host = remote_host
        self.remote_port = remote_port
        self.payload_type = payload_type
        self.dtmf_payload_type = dtmf_payload_type

        self._ssrc = int.from_bytes(os.urandom(4), "big")
        self._seq = random.randint(1000, 60000)
        self._timestamp = random.randint(10000, 500000)

        self._transport: asyncio.DatagramTransport | None = None
        self._running = False
        self._sender_task: asyncio.Task | None = None

        # Outbound queue holds 160-byte frames in the negotiated codec (PCMU or PCMA)
        self._outbound_frames: deque[bytes] = deque()
        self._outbound_remainder: bytes = b""
        self._last_dtmf_ts: int | None = None
        self._last_rx_seq: int | None = None
        self._rx_lost_packets = 0
        self._rx_packets = 0
        self._tx_packets = 0

        # Callbacks
        self.on_audio_frame: Callable[[bytes, bytes], Awaitable[None]] | None = None
        self.on_dtmf: Callable[[str], Awaitable[None]] | None = None

    @property
    def is_playing(self) -> bool:
        return len(self._outbound_frames) > 0

    async def start(self) -> None:
        """Bind UDP socket and start 20ms RTP pacing loop."""
        loop = asyncio.get_running_loop()
        bind_ip = "0.0.0.0" if self.local_host in ("", "0.0.0.0") else self.local_host
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if sys.platform == "win32":
            try:
                import ctypes

                SIO_UDP_CONNRESET = 0x9800000C
                dw_bytes = ctypes.c_ulong(0)
                in_buf = ctypes.c_int(0)
                ctypes.windll.ws2_32.WSAIoctl(
                    sock.fileno(),
                    SIO_UDP_CONNRESET,
                    ctypes.byref(in_buf),
                    ctypes.sizeof(in_buf),
                    None,
                    0,
                    ctypes.byref(dw_bytes),
                    None,
                    None,
                )
            except Exception:
                pass
        sock.bind((bind_ip, self.local_port))
        sock.setblocking(False)
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: _RTPProtocol(self),
            sock=sock,
        )
        self._running = True
        self._sender_task = asyncio.create_task(self._pacing_loop())
        logger.info(
            "RTP session started on %s:%d -> %s:%d (PT=%d)",
            bind_ip,
            self.local_port,
            self.remote_host,
            self.remote_port,
            self.payload_type,
        )

    async def stop(self) -> None:
        """Stop RTP pacing and close UDP socket."""
        self._running = False
        if self._sender_task:
            self._sender_task.cancel()
            try:
                await self._sender_task
            except asyncio.CancelledError:
                pass
            self._sender_task = None
        if self._transport:
            self._transport.close()
            self._transport = None
        self._outbound_frames.clear()
        self._outbound_remainder = b""
        logger.info(
            "RTP session stopped (port %d | rx=%d pkts, lost=%d pkts, tx=%d pkts)",
            self.local_port,
            self._rx_packets,
            self._rx_lost_packets,
            self._tx_packets,
        )

    def stats(self) -> dict[str, int]:
        """Return lightweight RTP packet and queue counters."""
        return {
            "rx_packets": self._rx_packets,
            "rx_lost_packets": self._rx_lost_packets,
            "tx_packets": self._tx_packets,
            "queued_frames": len(self._outbound_frames),
        }

    def clear_outbound(self) -> int:
        """Immediately flush queued outbound audio (for barge-in). Returns dropped frames."""
        dropped = len(self._outbound_frames)
        self._outbound_frames.clear()
        self._outbound_remainder = b""
        return dropped

    def enqueue_ulaw(self, ulaw_bytes: bytes) -> None:
        """Queue G.711 u-law 8kHz audio for transmission."""
        if not ulaw_bytes:
            return
        data = (
            ulaw_bytes
            if self.payload_type == RTP_PT_PCMU
            else ulaw_to_alaw(ulaw_bytes)
        )
        self._enqueue_codec_bytes(data)

    def enqueue_pcm16_8k(self, pcm_bytes: bytes) -> None:
        """Queue 16-bit 8kHz PCM audio for transmission."""
        if not pcm_bytes:
            return
        if self.payload_type == RTP_PT_PCMU:
            data = pcm16_to_ulaw(pcm_bytes)
        else:
            data = pcm16_to_alaw(pcm_bytes)
        self._enqueue_codec_bytes(data)

    def _enqueue_codec_bytes(self, data: bytes) -> None:
        buf = self._outbound_remainder + data
        full_len = (len(buf) // SAMPLES_PER_FRAME) * SAMPLES_PER_FRAME
        for i in range(0, full_len, SAMPLES_PER_FRAME):
            self._outbound_frames.append(buf[i : i + SAMPLES_PER_FRAME])
        self._outbound_remainder = buf[full_len:]

    def flush_outbound(self) -> None:
        """Pad and enqueue any trailing sub-frame bytes at the end of a response turn."""
        if not self._outbound_remainder:
            return
        pad_byte = b"\xff" if self.payload_type == RTP_PT_PCMU else b"\xd5"
        padded = self._outbound_remainder + pad_byte * (
            SAMPLES_PER_FRAME - len(self._outbound_remainder)
        )
        self._outbound_remainder = b""
        self._outbound_frames.append(padded)

    def _build_rtp_packet(self, payload: bytes, marker: bool = False) -> bytes:
        b0 = 0x80  # V=2, P=0, X=0, CC=0
        b1 = (0x80 if marker else 0x00) | (self.payload_type & 0x7F)
        header = struct.pack(
            "!BBHII",
            b0,
            b1,
            self._seq & 0xFFFF,
            self._timestamp & 0xFFFFFFFF,
            self._ssrc,
        )
        self._seq = (self._seq + 1) & 0xFFFF
        self._timestamp = (self._timestamp + SAMPLES_PER_FRAME) & 0xFFFFFFFF
        return header + payload

    async def _pacing_loop(self) -> None:
        """Send RTP frames at exact 20ms intervals using drift-compensated perf_counter."""
        next_tick = time.perf_counter()
        idle_ticks = 0
        was_playing = False

        while self._running:
            now = time.perf_counter()
            delay = next_tick - now
            if delay > 0.001:
                await asyncio.sleep(delay)
            next_tick += FRAME_DURATION_SEC
            # Prevent burst catch-up if OS scheduler stalled >100ms
            if time.perf_counter() - next_tick > 0.100:
                next_tick = time.perf_counter() + FRAME_DURATION_SEC

            if not self._transport:
                continue

            if self._outbound_frames:
                frame = self._outbound_frames.popleft()
                pkt = self._build_rtp_packet(frame, marker=not was_playing)
                self._transport.sendto(pkt, (self.remote_host, self.remote_port))
                self._tx_packets += 1
                was_playing = True
                idle_ticks = 0
            else:
                was_playing = False
                idle_ticks += 1
                # Send periodic silence frame every 500ms (25 ticks) for NAT/symmetric RTP keepalive
                if idle_ticks >= 25:
                    idle_ticks = 0
                    silence = (
                        SILENCE_ULAW_FRAME
                        if self.payload_type == RTP_PT_PCMU
                        else b"\xd5" * SAMPLES_PER_FRAME
                    )
                    pkt = self._build_rtp_packet(silence, marker=False)
                    self._transport.sendto(pkt, (self.remote_host, self.remote_port))

    def _on_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        if len(data) < 12:
            return

        # Symmetric RTP: lock onto actual remote source port if behind NAT
        if addr[0] == self.remote_host and addr[1] != self.remote_port:
            self.remote_port = addr[1]

        b0, b1, seq, ts, _ssrc = struct.unpack("!BBHII", data[:12])
        version = (b0 >> 6) & 0x03
        if version != 2:
            return

        cc = b0 & 0x0F
        has_ext = bool(b0 & 0x10)
        has_pad = bool(b0 & 0x20)
        pt = b1 & 0x7F

        offset = 12 + cc * 4
        if has_ext:
            if len(data) < offset + 4:
                return
            _, ext_len = struct.unpack("!HH", data[offset : offset + 4])
            offset += 4 + ext_len * 4

        end = len(data)
        if has_pad and end > offset:
            pad_len = data[-1]
            if 0 < pad_len <= end - offset:
                end -= pad_len

        payload = data[offset:end]
        if not payload:
            return

        # RFC 4733 DTMF event
        if pt == self.dtmf_payload_type and len(payload) >= 4:
            event = payload[0]
            end_bit = bool(payload[1] & 0x80)
            if end_bit and ts != self._last_dtmf_ts:
                self._last_dtmf_ts = ts
                digit = DTMF_MAP.get(event)
                if digit and self.on_dtmf:
                    asyncio.create_task(self.on_dtmf(digit))
            return

        # Audio payload
        if pt == RTP_PT_PCMU:
            ulaw_8k = payload
            pcm16_8k = ulaw_to_pcm16(ulaw_8k)
        elif pt == RTP_PT_PCMA:
            pcm16_8k = alaw_to_pcm16(payload)
            ulaw_8k = pcm16_to_ulaw(pcm16_8k)
        else:
            return

        if self._last_rx_seq is not None:
            delta = (seq - self._last_rx_seq) & 0xFFFF
            if 1 < delta < 1000:
                self._rx_lost_packets += delta - 1
        self._last_rx_seq = seq
        self._rx_packets += 1
        if self._rx_packets == 1:
            logger.info(
                "First inbound RTP audio packet from %s:%d (PT=%d, %d bytes)",
                addr[0],
                addr[1],
                pt,
                len(payload),
            )

        if self.on_audio_frame:
            asyncio.create_task(self.on_audio_frame(ulaw_8k, pcm16_8k))
