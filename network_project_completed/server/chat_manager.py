from __future__ import annotations
from typing import Any
from shared.protocol_types import CTRL, DATA, OK, ERROR, USER_LIST, CHAT_FROM
from auth_manager import require_login, send_ok, send_error


def handle_list_users(server: Any, session: Any) -> None:
    if not require_login(session):
        return
    with server.lock:
        users = sorted(server.online_users.keys())
    session.safe_send(CTRL, USER_LIST, {"users": users})


def handle_chat(server: Any, session: Any, data: dict) -> None:
    if not require_login(session):
        return
    target = str(data.get("target", "")).strip()
    message = str(data.get("message", ""))

    if not target or not message:
        send_error(session, "ERROR invalid CHAT request")
        return

    sender = session.username
    if target.lower() in {"all", "broadcast"}:
        count = 0
        with server.lock:
            targets = [s for u, s in server.online_users.items() if u != sender]
        for target_session in targets:
            target_session.safe_send(DATA, CHAT_FROM, {"from": sender, "message": message})
            count += 1
        send_ok(session, f"OK broadcast sent to {count} users")
        server.log(f"[CHAT] {sender} -> all: {message}")
        return

    if not server.db.user_exists(target):
        send_error(session, "ERROR target user not found")
        return

    with server.lock:
        target_session = server.online_users.get(target)
    if not target_session:
        send_error(session, "ERROR target user is offline")
        return

    target_session.safe_send(DATA, CHAT_FROM, {"from": sender, "message": message})
    send_ok(session, "OK message sent")
    server.log(f"[CHAT] {sender} -> {target}: {message}")
