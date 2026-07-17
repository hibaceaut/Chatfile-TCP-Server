from __future__ import annotations
from typing import Any
from shared.protocol_types import CTRL, OK, ERROR, AUTH_SUCCESS, AUTH_FAILED
from protocol import send_frame


def send_ok(session: Any, message: str = "OK", **extra) -> None:
    data = {"message": message, **extra}
    session.safe_send(CTRL, OK, data)


def send_error(session: Any, message: str) -> None:
    session.safe_send(CTRL, ERROR, {"message": message})


def require_login(session: Any) -> bool:
    if not session.username:
        send_error(session, "ERROR authentication required")
        return False
    return True


def handle_register(server: Any, session: Any, data: dict) -> None:
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    ok, msg = server.db.create_user(username, password)
    if ok:
        send_ok(session, "OK user registered")
        server.log(f"[REGISTER] {username}")
    else:
        send_error(session, msg)


def handle_login(server: Any, session: Any, data: dict) -> None:
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))

    if not server.db.verify_user(username, password):
        session.safe_send(CTRL, AUTH_FAILED, {"message": "AUTH_FAILED"})
        return

    with server.lock:
        if username in server.online_users:
            send_error(session, "ERROR user already logged in")
            return
        # If the same TCP session was already logged in, remove old username first.
        if session.username:
            server.online_users.pop(session.username, None)
        session.username = username
        server.online_users[username] = session

    session.safe_send(CTRL, AUTH_SUCCESS, {"message": "AUTH_SUCCESS", "username": username})
    server.log(f"[INFO] user {username} logged in")


def logout(server: Any, session: Any, notify: bool = True) -> None:
    old_username = session.username
    if old_username:
        with server.lock:
            if server.online_users.get(old_username) is session:
                server.online_users.pop(old_username, None)
        session.username = None
        if notify:
            send_ok(session, "OK logged out")
        server.log(f"[INFO] user {old_username} logged out")
    elif notify:
        send_error(session, "ERROR authentication required")
