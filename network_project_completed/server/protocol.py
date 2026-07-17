"""
Socket framing layer.

Every network frame is sent on the SAME TCP socket:
    [4-byte big-endian JSON-header length][JSON header][optional binary payload]

The JSON header contains channel/type/payload_length, so CTRL messages and DATA
messages are logically separated without using a second socket.
"""

from __future__ import annotations
import json
import socket
import struct
from typing import Any

MAX_HEADER_SIZE = 64 * 1024


class ProtocolError(Exception):
    pass


def _recvall(sock: socket.socket, n: int) -> bytes:
    chunks: list[bytes] = []
    remaining = n
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            raise ConnectionError("connection closed while reading frame")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def send_frame(
    sock: socket.socket,
    channel: str,
    msg_type: str,
    data: dict[str, Any] | None = None,
    payload: bytes = b"",
) -> None:
    if data is None:
        data = {}
    if not isinstance(payload, (bytes, bytearray)):
        raise TypeError("payload must be bytes")

    header = {
        "channel": channel,
        "type": msg_type,
        "payload_length": len(payload),
        "data": data,
    }
    header_bytes = json.dumps(header, ensure_ascii=False).encode("utf-8")
    if len(header_bytes) > MAX_HEADER_SIZE:
        raise ProtocolError("header too large")

    sock.sendall(struct.pack("!I", len(header_bytes)))
    sock.sendall(header_bytes)
    if payload:
        sock.sendall(payload)


def recv_frame(sock: socket.socket) -> dict[str, Any]:
    header_len_bytes = _recvall(sock, 4)
    header_len = struct.unpack("!I", header_len_bytes)[0]
    if header_len <= 0 or header_len > MAX_HEADER_SIZE:
        raise ProtocolError(f"invalid header length: {header_len}")

    header_bytes = _recvall(sock, header_len)
    try:
        header = json.loads(header_bytes.decode("utf-8"))
    except Exception as exc:
        raise ProtocolError("invalid JSON header") from exc

    payload_length = int(header.get("payload_length", 0))
    if payload_length < 0:
        raise ProtocolError("negative payload length")

    payload = _recvall(sock, payload_length) if payload_length else b""
    header["payload"] = payload
    return header
