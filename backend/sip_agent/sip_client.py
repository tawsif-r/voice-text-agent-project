"""Pure-Python asyncio RFC 3261 SIP User Agent for MiniSIPServer.

Handles:
- SIP REGISTER with MD5 Digest Authentication (401/407, qop=auth & legacy)
- Periodic registration refresh
- OPTIONS keepalive
- Incoming INVITE -> 100 Trying -> 180 Ringing -> 200 OK (SDP PCMU/PCMA + DTMF)
- ACK, BYE, CANCEL, and bot-initiated BYE / REFER
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
import socket
import sys
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from sip_agent.rtp_session import RTP_PT_PCMA, RTP_PT_PCMU, RTPSession

logger = logging.getLogger(__name__)


def _gen_tag() -> str:
    return os.urandom(6).hex()


def _gen_branch() -> str:
    return "z9hG4bK-" + os.urandom(8).hex()


def _gen_call_id(host: str) -> str:
    return f"{os.urandom(8).hex()}@{host}"


def detect_local_ip(remote_host: str, remote_port: int = 5060) -> str:
    """Detect the local IPv4 address used to reach the SIP server."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect((remote_host, remote_port))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


@dataclass
class SIPMessage:
    start_line: str
    headers: dict[str, list[str]]
    body: str

    @property
    def is_request(self) -> bool:
        return not self.start_line.startswith("SIP/2.0")

    @property
    def method(self) -> str:
        if self.is_request:
            return self.start_line.split(" ", 1)[0].upper()
        cseq = self.header("cseq") or ""
        parts = cseq.split()
        return parts[1].upper() if len(parts) > 1 else ""

    @property
    def status_code(self) -> int:
        if self.is_request:
            return 0
        parts = self.start_line.split(" ", 2)
        try:
            return int(parts[1])
        except (IndexError, ValueError):
            return 0

    def header(self, name: str) -> str | None:
        vals = self.headers.get(name.lower())
        return vals[0] if vals else None

    def header_all(self, name: str) -> list[str]:
        return self.headers.get(name.lower(), [])


def parse_sip_message(raw: bytes) -> SIPMessage | None:
    """Parse a raw UDP SIP datagram into SIPMessage."""
    text = raw.decode("utf-8", errors="replace")
    if "\r\n\r\n" in text:
        head, body = text.split("\r\n\r\n", 1)
    elif "\n\n" in text:
        head, body = text.split("\n\n", 1)
    else:
        head, body = text, ""

    lines = [ln.rstrip("\r") for ln in head.split("\n") if ln.strip()]
    if not lines:
        return None

    start_line = lines[0]
    headers: dict[str, list[str]] = {}
    last_key: str | None = None

    # Compact SIP header aliases (RFC 3261 Section 7.3.3)
    compact_map = {
        "f": "from",
        "t": "to",
        "v": "via",
        "i": "call-id",
        "m": "contact",
        "c": "content-type",
        "l": "content-length",
        "k": "supported",
    }

    for line in lines[1:]:
        if line[0] in (" ", "\t") and last_key:
            headers[last_key][-1] += " " + line.strip()
            continue
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        key = k.strip().lower()
        key = compact_map.get(key, key)
        headers.setdefault(key, []).append(v.strip())
        last_key = key

    return SIPMessage(start_line=start_line, headers=headers, body=body)


def parse_auth_challenge(header_val: str) -> dict[str, str]:
    """Parse WWW-Authenticate or Proxy-Authenticate Digest parameters."""
    params: dict[str, str] = {}
    for match in re.finditer(r'(\w+)\s*=\s*(?:"([^"]*)"|([^\s,]+))', header_val):
        key = match.group(1).lower()
        val = match.group(2) if match.group(2) is not None else match.group(3)
        params[key] = val
    return params


def build_digest_auth(
    username: str,
    password: str,
    method: str,
    uri: str,
    challenge: dict[str, str],
    nc: str = "00000001",
) -> str:
    """Compute RFC 2617 / 3261 Digest Authentication header value."""
    realm = challenge.get("realm", "")
    nonce = challenge.get("nonce", "")
    qop = challenge.get("qop", "")
    opaque = challenge.get("opaque", "")
    algorithm = challenge.get("algorithm", "MD5").upper()

    ha1 = hashlib.md5(f"{username}:{realm}:{password}".encode()).hexdigest()
    if algorithm == "MD5-SESS":
        cnonce = os.urandom(8).hex()
        ha1 = hashlib.md5(f"{ha1}:{nonce}:{cnonce}".encode()).hexdigest()
    else:
        cnonce = os.urandom(8).hex()

    ha2 = hashlib.md5(f"{method}:{uri}".encode()).hexdigest()

    qop_options = [q.strip().lower() for q in qop.split(",") if q.strip()]
    if "auth" in qop_options:
        resp_raw = f"{ha1}:{nonce}:{nc}:{cnonce}:auth:{ha2}"
        response = hashlib.md5(resp_raw.encode()).hexdigest()
        parts = [
            f'Digest username="{username}"',
            f'realm="{realm}"',
            f'nonce="{nonce}"',
            f'uri="{uri}"',
            f'response="{response}"',
            'algorithm=MD5',
            'qop=auth',
            f'nc={nc}',
            f'cnonce="{cnonce}"',
        ]
    else:
        resp_raw = f"{ha1}:{nonce}:{ha2}"
        response = hashlib.md5(resp_raw.encode()).hexdigest()
        parts = [
            f'Digest username="{username}"',
            f'realm="{realm}"',
            f'nonce="{nonce}"',
            f'uri="{uri}"',
            f'response="{response}"',
            'algorithm=MD5',
        ]

    if opaque:
        parts.append(f'opaque="{opaque}"')

    return ", ".join(parts)


@dataclass
class SDPInfo:
    remote_ip: str
    remote_port: int
    payload_type: int
    dtmf_payload_type: int = 101


def parse_sdp(body: str) -> SDPInfo | None:
    """Extract media IP, port, and preferred G.711 codec from SDP."""
    ip_match = re.search(r"^c=IN IP4\s+(\S+)", body, re.MULTILINE)
    m_match = re.search(r"^m=audio\s+(\d+)\s+RTP/AVP\s+(.+)$", body, re.MULTILINE)
    if not ip_match or not m_match:
        return None

    remote_ip = ip_match.group(1).strip()
    remote_port = int(m_match.group(1))
    offered_pts = [int(p) for p in m_match.group(2).split() if p.isdigit()]

    # Detect telephone-event dynamic PT if offered
    dtmf_pt = 101
    for pt_match in re.finditer(
        r"^a=rtpmap:(\d+)\s+telephone-event/8000", body, re.MULTILINE | re.IGNORECASE
    ):
        dtmf_pt = int(pt_match.group(1))
        break

    # Prefer PCMU (0), fallback to PCMA (8)
    chosen_pt = RTP_PT_PCMU
    if RTP_PT_PCMU in offered_pts:
        chosen_pt = RTP_PT_PCMU
    elif RTP_PT_PCMA in offered_pts:
        chosen_pt = RTP_PT_PCMA
    elif offered_pts:
        chosen_pt = offered_pts[0]

    return SDPInfo(
        remote_ip=remote_ip,
        remote_port=remote_port,
        payload_type=chosen_pt,
        dtmf_payload_type=dtmf_pt,
    )


def build_sdp(
    local_ip: str,
    rtp_port: int,
    payload_type: int,
    dtmf_pt: int = 101,
) -> str:
    """Generate an SDP answer for G.711 PCMU/PCMA + RFC 4733 DTMF."""
    codec_name = "PCMU" if payload_type == RTP_PT_PCMU else "PCMA"
    lines = [
        "v=0",
        f"o=SipBot 1 1 IN IP4 {local_ip}",
        "s=AI Call Center Session",
        f"c=IN IP4 {local_ip}",
        "t=0 0",
        f"m=audio {rtp_port} RTP/AVP {payload_type} {dtmf_pt}",
        f"a=rtpmap:{payload_type} {codec_name}/8000",
        f"a=rtpmap:{dtmf_pt} telephone-event/8000",
        "a=fmtp:" + str(dtmf_pt) + " 0-16",
        "a=ptime:20",
        "a=sendrecv",
    ]
    return "\r\n".join(lines) + "\r\n"


@dataclass
class ActiveCall:
    call_id: str
    caller_uri: str
    caller_display: str
    remote_contact: str
    local_tag: str
    remote_from: str
    remote_to: str
    remote_addr: tuple[str, int]
    rtp_session: RTPSession
    cseq_out: int = 1
    record_routes: list[str] = field(default_factory=list)


class _SIPProtocol(asyncio.DatagramProtocol):
    def __init__(self, client: SIPClient) -> None:
        self.client = client

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.client._on_datagram(data, addr)

    def error_received(self, exc: Exception) -> None:
        logger.warning("SIP UDP socket error: %s", exc)


class SIPClient:
    """Asyncio SIP User Agent supporting registration and concurrent incoming calls."""

    def __init__(
        self,
        server_host: str,
        server_port: int,
        domain: str,
        username: str,
        password: str,
        display_name: str,
        local_host: str,
        local_port: int,
        rtp_port_start: int = 10000,
        rtp_port_end: int = 10100,
        register_expires: int = 120,
        max_concurrent_calls: int = 5,
    ) -> None:
        self.server_host = server_host
        self.server_port = server_port
        self.domain = domain or server_host
        self.username = username
        self.password = password
        self.display_name = display_name

        if local_host in ("", "0.0.0.0"):
            self.advertised_ip = detect_local_ip(server_host, server_port)
            self.bind_ip = "0.0.0.0"
        else:
            self.advertised_ip = local_host
            self.bind_ip = local_host

        self.local_port = local_port
        self.rtp_port_start = rtp_port_start
        self.rtp_port_end = rtp_port_end
        self.register_expires = register_expires
        self.max_concurrent_calls = max_concurrent_calls

        self._transport: asyncio.DatagramTransport | None = None
        self._running = False
        self._reg_task: asyncio.Task | None = None

        self._reg_call_id = _gen_call_id(self.advertised_ip)
        self._reg_tag = _gen_tag()
        self._reg_cseq = 1
        self._registered_event = asyncio.Event()

        self._used_rtp_ports: set[int] = set()
        self._calls: dict[str, ActiveCall] = {}
        self._transfer_futures: dict[str, asyncio.Future[bool]] = {}

        # Lifecycle callbacks
        self.on_call_started: Callable[[ActiveCall], Awaitable[None]] | None = None
        self.on_call_ended: Callable[[str, str], Awaitable[None]] | None = None

    @property
    def active_calls(self) -> dict[str, ActiveCall]:
        return self._calls

    async def start(self) -> None:
        """Bind SIP UDP socket and begin registration loop."""
        loop = asyncio.get_running_loop()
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
        sock.bind((self.bind_ip, self.local_port))
        sock.setblocking(False)
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: _SIPProtocol(self),
            sock=sock,
        )
        self._running = True
        logger.info(
            "SIP UA listening on %s:%d (advertised %s:%d) -> Server %s:%d",
            self.bind_ip,
            self.local_port,
            self.advertised_ip,
            self.local_port,
            self.server_host,
            self.server_port,
        )
        self._reg_task = asyncio.create_task(self._register_loop())

    async def stop(self) -> None:
        """Hang up active calls, unregister, and close SIP socket."""
        self._running = False
        if self._reg_task:
            self._reg_task.cancel()
            try:
                await self._reg_task
            except asyncio.CancelledError:
                pass

        for call_id in list(self._calls.keys()):
            await self.hangup(call_id, reason="Shutdown")

        if self._transport:
            self._send_register(expires=0)
            await asyncio.sleep(0.1)
            self._transport.close()
            self._transport = None
        logger.info("SIP UA stopped")

    def _allocate_rtp_port(self) -> int:
        # Original implementation (did not check if OS port is already bound):
        # for port in range(self.rtp_port_start, self.rtp_port_end + 1, 2):
        #     if port not in self._used_rtp_ports:
        #         self._used_rtp_ports.add(port)
        #         return port
        bind_ip = "0.0.0.0" if self.bind_ip in ("", "0.0.0.0") else self.bind_ip
        for port in range(self.rtp_port_start, self.rtp_port_end + 1, 2):
            if port in self._used_rtp_ports:
                continue
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                probe.bind((bind_ip, port))
            except OSError:
                continue
            finally:
                probe.close()
            self._used_rtp_ports.add(port)
            return port
        raise RuntimeError("No free RTP ports available")

    def _release_rtp_port(self, port: int) -> None:
        self._used_rtp_ports.discard(port)

    def _send_raw(self, msg: str, addr: tuple[str, int] | None = None) -> None:
        if not self._transport:
            return
        target = addr or (self.server_host, self.server_port)
        self._transport.sendto(msg.encode("utf-8"), target)

    def _send_register(
        self,
        expires: int | None = None,
        auth_header_name: str | None = None,
        auth_header_val: str | None = None,
    ) -> None:
        exp = self.register_expires if expires is None else expires
        aor = f"sip:{self.username}@{self.domain}"
        request_uri = f"sip:{self.domain}"
        branch = _gen_branch()
        contact = f"<sip:{self.username}@{self.advertised_ip}:{self.local_port}>"

        lines = [
            f"REGISTER {request_uri} SIP/2.0",
            f"Via: SIP/2.0/UDP {self.advertised_ip}:{self.local_port};branch={branch};rport",
            "Max-Forwards: 70",
            f'From: "{self.display_name}" <{aor}>;tag={self._reg_tag}',
            f"To: <{aor}>",
            f"Call-ID: {self._reg_call_id}",
            f"CSeq: {self._reg_cseq} REGISTER",
            f"Contact: {contact}",
            f"Expires: {exp}",
            "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS, REFER",
            "User-Agent: Python-AI-CallCenter/1.0",
        ]
        if auth_header_name and auth_header_val:
            lines.append(f"{auth_header_name}: {auth_header_val}")
        lines.append("Content-Length: 0")
        lines.append("")
        lines.append("")

        self._reg_cseq += 1
        self._send_raw("\r\n".join(lines))

    async def _register_loop(self) -> None:
        while self._running:
            self._registered_event.clear()
            self._send_register()
            try:
                await asyncio.wait_for(self._registered_event.wait(), timeout=10.0)
            except asyncio.TimeoutError:
                logger.warning(
                    "SIP REGISTER timeout to %s:%d — retrying in 5s",
                    self.server_host,
                    self.server_port,
                )
                await asyncio.sleep(5)
                continue

            # Refresh at 75% of expiry
            sleep_sec = max(15, int(self.register_expires * 0.75))
            await asyncio.sleep(sleep_sec)

    def _on_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        msg = parse_sip_message(data)
        if not msg:
            return

        if msg.is_request:
            method = msg.method
            if method == "INVITE":
                asyncio.create_task(self._handle_invite(msg, addr))
            elif method == "ACK":
                self._handle_ack(msg)
            elif method == "BYE":
                asyncio.create_task(self._handle_bye(msg, addr))
            elif method == "CANCEL":
                asyncio.create_task(self._handle_cancel(msg, addr))
            elif method == "OPTIONS":
                self._handle_options(msg, addr)
            else:
                self._send_simple_response(msg, 405, "Method Not Allowed", addr)
        else:
            self._handle_response(msg)

    def _handle_response(self, msg: SIPMessage) -> None:
        code = msg.status_code
        method = msg.method

        if method == "REGISTER":
            if code == 200:
                logger.info(
                    "SIP Registered as sip:%s@%s", self.username, self.domain
                )
                self._registered_event.set()
            elif code in (401, 407):
                chal_hdr = (
                    msg.header("www-authenticate")
                    if code == 401
                    else msg.header("proxy-authenticate")
                )
                if not chal_hdr:
                    logger.error("SIP %d missing auth challenge header", code)
                    return
                challenge = parse_auth_challenge(chal_hdr)
                auth_val = build_digest_auth(
                    username=self.username,
                    password=self.password,
                    method="REGISTER",
                    uri=f"sip:{self.domain}",
                    challenge=challenge,
                )
                hdr_name = "Authorization" if code == 401 else "Proxy-Authorization"
                self._send_register(auth_header_name=hdr_name, auth_header_val=auth_val)
            elif code >= 400:
                logger.error("SIP REGISTER failed: %s", msg.start_line)
        elif method == "REFER":
            call_id = msg.header("call-id") or ""
            fut = self._transfer_futures.get(call_id)
            if fut is not None and not fut.done():
                if 200 <= code < 300:
                    fut.set_result(True)
                elif code >= 400:
                    logger.warning("SIP REFER rejected for call %s: %s", call_id, msg.start_line)
                    fut.set_result(False)

    def _send_simple_response(
        self,
        req: SIPMessage,
        code: int,
        reason: str,
        addr: tuple[str, int],
        extra_headers: list[str] | None = None,
        body: str = "",
        content_type: str | None = None,
    ) -> None:
        lines = [f"SIP/2.0 {code} {reason}"]
        for via in req.header_all("via"):
            lines.append(f"Via: {via}")
        if req.header("from"):
            lines.append(f"From: {req.header('from')}")
        to_hdr = req.header("to") or ""
        if ";tag=" not in to_hdr.lower() and code > 100:
            to_hdr = f"{to_hdr};tag={_gen_tag()}"
        lines.append(f"To: {to_hdr}")
        if req.header("call-id"):
            lines.append(f"Call-ID: {req.header('call-id')}")
        if req.header("cseq"):
            lines.append(f"CSeq: {req.header('cseq')}")
        if extra_headers:
            lines.extend(extra_headers)
        body_bytes = body.encode("utf-8")
        if content_type and body_bytes:
            lines.append(f"Content-Type: {content_type}")
        lines.append(f"Content-Length: {len(body_bytes)}")
        lines.append("")
        lines.append(body)
        self._send_raw("\r\n".join(lines), addr)

    def _handle_options(self, req: SIPMessage, addr: tuple[str, int]) -> None:
        self._send_simple_response(
            req,
            200,
            "OK",
            addr,
            extra_headers=["Allow: INVITE, ACK, CANCEL, BYE, OPTIONS, REFER"],
        )

    async def _handle_invite(self, req: SIPMessage, addr: tuple[str, int]) -> None:
        call_id = req.header("call-id") or _gen_call_id(self.advertised_ip)
        from_hdr = req.header("from") or ""
        to_hdr = req.header("to") or ""

        # Retransmitted INVITE for an already active call -> resend 200 OK
        if call_id in self._calls:
            logger.debug("Duplicate INVITE for active call %s", call_id)
            return

        if len(self._calls) >= self.max_concurrent_calls:
            logger.warning("Max concurrent calls reached; rejecting %s", call_id)
            self._send_simple_response(req, 486, "Busy Here", addr)
            return

        sdp = parse_sdp(req.body)
        if not sdp:
            logger.warning("INVITE missing valid audio SDP for %s", call_id)
            self._send_simple_response(req, 488, "Not Acceptable Here", addr)
            return

        # 100 Trying + 180 Ringing
        self._send_simple_response(req, 100, "Trying", addr)

        local_tag = _gen_tag()
        to_with_tag = (
            to_hdr if ";tag=" in to_hdr.lower() else f"{to_hdr};tag={local_tag}"
        )

        ringing_lines = [
            "SIP/2.0 180 Ringing",
            *[f"Via: {v}" for v in req.header_all("via")],
            f"From: {from_hdr}",
            f"To: {to_with_tag}",
            f"Call-ID: {call_id}",
            f"CSeq: {req.header('cseq')}",
            f"Contact: <sip:{self.username}@{self.advertised_ip}:{self.local_port}>",
            "Content-Length: 0",
            "",
            "",
        ]
        self._send_raw("\r\n".join(ringing_lines), addr)

        # Allocate RTP port and start media session
        rtp_port = self._allocate_rtp_port()
        rtp = RTPSession(
            local_host=self.bind_ip,
            local_port=rtp_port,
            remote_host=sdp.remote_ip,
            remote_port=sdp.remote_port,
            payload_type=sdp.payload_type,
            dtmf_payload_type=sdp.dtmf_payload_type,
        )
        await rtp.start()

        # Extract caller info
        uri_match = re.search(r"<([^>]+)>", from_hdr)
        caller_uri = uri_match.group(1) if uri_match else from_hdr
        disp_match = re.match(r'^"?([^"<]+)"?\s*<', from_hdr)
        caller_display = disp_match.group(1).strip() if disp_match else caller_uri

        contact_hdr = req.header("contact") or ""
        c_match = re.search(r"<([^>]+)>", contact_hdr)
        remote_contact = c_match.group(1) if c_match else caller_uri

        call = ActiveCall(
            call_id=call_id,
            caller_uri=caller_uri,
            caller_display=caller_display,
            remote_contact=remote_contact,
            local_tag=local_tag,
            remote_from=from_hdr,
            remote_to=to_with_tag,
            remote_addr=addr,
            rtp_session=rtp,
            record_routes=req.header_all("record-route"),
        )
        self._calls[call_id] = call

        # Answer with 200 OK + SDP
        answer_sdp = build_sdp(
            self.advertised_ip,
            rtp_port,
            sdp.payload_type,
            sdp.dtmf_payload_type,
        )
        ok_lines = [
            "SIP/2.0 200 OK",
            *[f"Via: {v}" for v in req.header_all("via")],
            *[f"Record-Route: {rr}" for rr in call.record_routes],
            f"From: {from_hdr}",
            f"To: {to_with_tag}",
            f"Call-ID: {call_id}",
            f"CSeq: {req.header('cseq')}",
            f"Contact: <sip:{self.username}@{self.advertised_ip}:{self.local_port}>",
            "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS, REFER",
            "Content-Type: application/sdp",
            f"Content-Length: {len(answer_sdp.encode('utf-8'))}",
            "",
            answer_sdp,
        ]
        self._send_raw("\r\n".join(ok_lines), addr)
        logger.info("Answered incoming call %s from %s", call_id, caller_display)

        if self.on_call_started:
            asyncio.create_task(self.on_call_started(call))

    def _handle_ack(self, req: SIPMessage) -> None:
        call_id = req.header("call-id")
        if call_id in self._calls:
            logger.debug("Received ACK for call %s", call_id)

    async def _handle_bye(self, req: SIPMessage, addr: tuple[str, int]) -> None:
        call_id = req.header("call-id") or ""
        self._send_simple_response(req, 200, "OK", addr)
        await self._teardown_call(call_id, reason="Caller hung up")

    async def _handle_cancel(self, req: SIPMessage, addr: tuple[str, int]) -> None:
        call_id = req.header("call-id") or ""
        self._send_simple_response(req, 200, "OK", addr)
        await self._teardown_call(call_id, reason="Call cancelled")

    async def hangup(self, call_id: str, reason: str = "Agent ended call") -> None:
        """Initiate SIP BYE from our side and clean up the call."""
        call = self._calls.get(call_id)
        if not call:
            return

        branch = _gen_branch()
        lines = [
            f"BYE {call.remote_contact} SIP/2.0",
            f"Via: SIP/2.0/UDP {self.advertised_ip}:{self.local_port};branch={branch};rport",
            "Max-Forwards: 70",
            f"From: {call.remote_to}",
            f"To: {call.remote_from}",
            f"Call-ID: {call.call_id}",
            f"CSeq: {call.cseq_out} BYE",
            f"Contact: <sip:{self.username}@{self.advertised_ip}:{self.local_port}>",
            "Content-Length: 0",
            "",
            "",
        ]
        call.cseq_out += 1
        self._send_raw("\r\n".join(lines), call.remote_addr)
        await self._teardown_call(call_id, reason=reason)

    async def transfer(self, call_id: str, target_extension: str) -> None:
        """Send SIP REFER to transfer the caller to another extension/agent."""
        call = self._calls.get(call_id)
        if not call:
            return
        refer_to = (
            target_extension
            if target_extension.startswith("sip:")
            else f"sip:{target_extension}@{self.domain}"
        )
        branch = _gen_branch()
        lines = [
            f"REFER {call.remote_contact} SIP/2.0",
            f"Via: SIP/2.0/UDP {self.advertised_ip}:{self.local_port};branch={branch};rport",
            "Max-Forwards: 70",
            f"From: {call.remote_to}",
            f"To: {call.remote_from}",
            f"Call-ID: {call.call_id}",
            f"CSeq: {call.cseq_out} REFER",
            f"Refer-To: <{refer_to}>",
            f"Referred-By: <sip:{self.username}@{self.domain}>",
            "Content-Length: 0",
            "",
            "",
        ]
        call.cseq_out += 1
        self._send_raw("\r\n".join(lines), call.remote_addr)
        logger.info("Sent REFER for call %s -> %s", call_id, refer_to)

    async def transfer_with_result(
        self, call_id: str, target_extension: str, timeout_seconds: float = 5.0
    ) -> bool:
        """Send SIP REFER and await 202/200 acceptance or 4xx/timeout failure."""
        if call_id not in self._calls:
            return False
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[bool] = loop.create_future()
        self._transfer_futures[call_id] = fut
        try:
            await self.transfer(call_id, target_extension)
            return await asyncio.wait_for(fut, timeout=timeout_seconds)
        except asyncio.TimeoutError:
            logger.warning("SIP REFER timeout for call %s -> %s", call_id, target_extension)
            return False
        finally:
            self._transfer_futures.pop(call_id, None)

    async def _teardown_call(self, call_id: str, reason: str) -> None:
        call = self._calls.pop(call_id, None)
        if not call:
            return
        await call.rtp_session.stop()
        self._release_rtp_port(call.rtp_session.local_port)
        logger.info("Call %s ended (%s)", call_id, reason)
        if self.on_call_ended:
            await self.on_call_ended(call_id, reason)
