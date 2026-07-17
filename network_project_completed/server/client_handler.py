from __future__ import annotations
import socket
import threading
from typing import Any

from protocol import recv_frame, send_frame, ProtocolError
from shared.protocol_types import (
    CTRL,
    DATA,
    REGISTER,
    LOGIN,
    LOGOUT,
    EXIT,
    LIST_USERS,
    LIST_FILES,
    UPLOAD,
    SHARE,
    ACCEPT_FILE,
    REJECT_FILE,
    PING,
    HELP,
    STATUS,
    OK,
    ERROR,
    PONG,
    CHAT,
    FILE_CHUNK,
    END_FILE,
)
from auth_manager import handle_register, handle_login, logout, send_ok, send_error
from chat_manager import handle_list_users, handle_chat
from file_manager import (
    handle_upload_start,
    handle_file_chunk,
    handle_end_file,
    handle_list_files,
    handle_share,
    handle_accept_file,
    handle_reject_file,
)


class ClientSession:
    def __init__(self, sock: socket.socket, addr):
        self.sock = sock
        self.addr = addr
        self.username: str | None = None
        self.send_lock = threading.Lock()
        self.active_upload = None
        self.active_upload_storage_name = None
        self.alive = True

    def safe_send(self, channel: str, msg_type: str, data: dict | None = None, payload: bytes = b"") -> None:
        with self.send_lock:
            send_frame(self.sock, channel, msg_type, data or {}, payload)


def handle_client(server: Any, conn: socket.socket, addr) -> None:
    session = ClientSession(conn, addr)
    server.log(f"[CONNECT] {addr}")

    try:
        while session.alive:
            try:
                frame = recv_frame(conn)
            except ConnectionError:
                break
            except ProtocolError as exc:
                send_error(session, f"ERROR invalid command: {exc}")
                continue

            channel = frame.get("channel")
            msg_type = frame.get("type")
            data = frame.get("data", {}) or {}

            try:
                if channel == CTRL:
                    dispatch_control(server, session, msg_type, data)
                    if msg_type == EXIT:
                        break
                elif channel == DATA:
                    dispatch_data(server, session, msg_type, frame)
                else:
                    send_error(session, "ERROR invalid command")
            except Exception as exc:
                server.log(f"[ERROR] handler exception for {addr}: {exc}")
                try:
                    send_error(session, f"ERROR server error: {exc}")
                except Exception:
                    pass
    finally:
        cleanup_session(server, session)


def dispatch_control(server: Any, session: ClientSession, msg_type: str, data: dict) -> None:
    if msg_type == REGISTER:
        handle_register(server, session, data)
    elif msg_type == LOGIN:
        handle_login(server, session, data)
    elif msg_type == LOGOUT:
        logout(server, session, notify=True)
    elif msg_type == LIST_USERS:
        handle_list_users(server, session)
    elif msg_type == LIST_FILES:
        handle_list_files(server, session)
    elif msg_type == UPLOAD:
        handle_upload_start(server, session, data)
    elif msg_type == SHARE:
        handle_share(server, session, data)
    elif msg_type == ACCEPT_FILE:
        handle_accept_file(server, session, data)
    elif msg_type == REJECT_FILE:
        handle_reject_file(server, session, data)
    elif msg_type == PING:
        session.safe_send(CTRL, PONG, {"message": "PONG"})
    elif msg_type == HELP:
        session.safe_send(
            CTRL,
            OK,
            {"message": "OK commands: register, login, logout, users, files, chat, upload, share, accept, reject, status, ping, exit"},
        )
    elif msg_type == STATUS:
        if session.username:
            send_ok(session, f"OK logged_in username={session.username}")
        else:
            send_ok(session, "OK not_logged_in")
    elif msg_type == EXIT:
        send_ok(session, "OK goodbye")
        session.alive = False
    else:
        send_error(session, "ERROR invalid command")


def dispatch_data(server: Any, session: ClientSession, msg_type: str, frame: dict) -> None:
    if msg_type == CHAT:
        handle_chat(server, session, frame.get("data", {}) or {})
    elif msg_type == FILE_CHUNK:
        handle_file_chunk(server, session, frame)
    elif msg_type == END_FILE:
        handle_end_file(server, session, frame.get("data", {}) or {})
    else:
        send_error(session, "ERROR invalid command")


def cleanup_session(server: Any, session: ClientSession) -> None:
    if session.active_upload:
        session.active_upload.cleanup()
        session.active_upload = None
        server.log(f"[ERROR] connection lost during transfer from {session.addr}")
    username = session.username
    if username:
        with server.lock:
            if server.online_users.get(username) is session:
                server.online_users.pop(username, None)
        server.log(f"[DISCONNECT] {username} removed from online users")
    try:
        session.sock.close()
    except Exception:
        pass
