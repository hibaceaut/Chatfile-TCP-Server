from __future__ import annotations
import os
import threading
import time
from pathlib import Path
from typing import Any

from shared.protocol_types import (
    CTRL,
    DATA,
    OK,
    ERROR,
    FILE_LIST,
    SHARE_REQUEST,
    SHARE_ACCEPTED,
    SHARE_REJECTED,
    FILE_CHUNK,
    END_FILE,
    CHUNK_SIZE,
)
from shared.utils import is_safe_filename
from auth_manager import require_login, send_ok, send_error


class ActiveUpload:
    def __init__(self, filename: str, size: int, temp_path: Path, final_path: Path):
        self.filename = filename
        self.size = size
        self.temp_path = temp_path
        self.final_path = final_path
        self.received = 0
        self.chunk_count = 0
        self.file = open(temp_path, "wb")

    def close(self) -> None:
        try:
            self.file.close()
        except Exception:
            pass

    def cleanup(self) -> None:
        self.close()
        try:
            self.temp_path.unlink(missing_ok=True)
        except Exception:
            pass


def handle_upload_start(server: Any, session: Any, data: dict) -> None:
    if not require_login(session):
        return

    filename = str(data.get("filename", "")).strip()
    try:
        filesize = int(data.get("filesize", 0))
    except (TypeError, ValueError):
        filesize = 0

    if not is_safe_filename(filename):
        send_error(session, "ERROR invalid filename")
        return
    if filesize <= 0:
        send_error(session, "ERROR invalid filesize")
        return

    if session.active_upload:
        session.active_upload.cleanup()
        session.active_upload = None

    timestamp = int(time.time() * 1000)
    storage_name = f"{session.username}_{timestamp}_{filename}"
    final_path = server.upload_dir / storage_name
    temp_path = server.upload_dir / f"{storage_name}.part"
    session.active_upload = ActiveUpload(filename, filesize, temp_path, final_path)
    session.active_upload_storage_name = storage_name

    send_ok(session, "OK upload ready", filename=filename, filesize=filesize)
    server.log(f"[UPLOAD_START] {session.username}: {filename} ({filesize} bytes)")


def handle_file_chunk(server: Any, session: Any, frame: dict) -> None:
    if not require_login(session):
        return
    upload = session.active_upload
    if not upload:
        send_error(session, "ERROR invalid chunk")
        return

    data = frame.get("data", {})
    filename = str(data.get("filename", ""))
    payload: bytes = frame.get("payload", b"")

    if filename != upload.filename or not payload:
        send_error(session, "ERROR invalid chunk")
        return
    if upload.received + len(payload) > upload.size:
        upload.cleanup()
        session.active_upload = None
        send_error(session, "ERROR invalid chunk")
        return

    upload.file.write(payload)
    upload.received += len(payload)
    upload.chunk_count += 1


def handle_end_file(server: Any, session: Any, data: dict) -> None:
    if not require_login(session):
        return
    upload = session.active_upload
    if not upload:
        send_error(session, "ERROR no active transfer found")
        return

    filename = str(data.get("filename", ""))
    if filename != upload.filename:
        send_error(session, "ERROR invalid END_FILE")
        return

    upload.close()
    if upload.received != upload.size:
        upload.cleanup()
        session.active_upload = None
        send_error(session, "ERROR connection lost during transfer")
        server.log(f"[ERROR] incomplete upload from {session.username}: {filename}")
        return

    os.replace(upload.temp_path, upload.final_path)
    file_id = server.db.add_file(
        owner=session.username,
        filename=upload.filename,
        storage_name=session.active_upload_storage_name,
        size=upload.size,
    )
    server.log(f"[INFO] file {upload.filename} uploaded by {session.username}")
    session.active_upload = None
    session.active_upload_storage_name = None
    send_ok(session, "OK file uploaded", filename=filename, file_id=file_id, bytes=upload.received)


def handle_list_files(server: Any, session: Any) -> None:
    if not require_login(session):
        return
    files = server.db.list_files_for_user(session.username)
    session.safe_send(CTRL, FILE_LIST, {"files": files})


def handle_share(server: Any, session: Any, data: dict) -> None:
    if not require_login(session):
        return
    filename = str(data.get("filename", "")).strip()
    target_user = str(data.get("target_user", "")).strip()

    if not filename or not target_user:
        send_error(session, "ERROR invalid SHARE request")
        return

    file_row = server.db.get_owned_file(session.username, filename)
    if not file_row:
        send_error(session, "ERROR file not found")
        return
    if not server.db.user_exists(target_user):
        send_error(session, "ERROR target user not found")
        return

    with server.lock:
        target_session = server.online_users.get(target_user)
    if not target_session:
        send_error(session, "ERROR target user is offline")
        server.log(f"[ERROR] target user {target_user} is offline")
        return

    server.db.create_or_update_share(file_row["id"], session.username, target_user, "pending")
    target_session.safe_send(
        CTRL,
        SHARE_REQUEST,
        {
            "from": session.username,
            "filename": filename,
            "size": file_row["size"],
            "message": f"SHARE_REQUEST {session.username} {filename}",
        },
    )
    send_ok(session, "OK share request sent", filename=filename, target_user=target_user)
    server.log(f"[SHARE] {session.username} -> {target_user}: {filename}")


def handle_accept_file(server: Any, session: Any, data: dict) -> None:
    if not require_login(session):
        return
    filename = str(data.get("filename", "")).strip()
    share = server.db.get_pending_share(session.username, filename)
    if not share:
        send_error(session, "ERROR file not found")
        return

    server.db.update_share_status(share["share_id"], "accepted")
    session.safe_send(CTRL, SHARE_ACCEPTED, {"filename": filename, "owner": share["owner"]})

    with server.lock:
        owner_session = server.online_users.get(share["owner"])
    if owner_session:
        owner_session.safe_send(
            CTRL,
            SHARE_ACCEPTED,
            {"filename": filename, "target_user": session.username},
        )

    # Send the accepted file in a separate thread so this handler can continue.
    threading.Thread(
        target=stream_file_to_client,
        args=(server, session, share),
        daemon=True,
    ).start()


def handle_reject_file(server: Any, session: Any, data: dict) -> None:
    if not require_login(session):
        return
    filename = str(data.get("filename", "")).strip()
    share = server.db.get_pending_share(session.username, filename)
    if not share:
        send_error(session, "ERROR file not found")
        return

    server.db.update_share_status(share["share_id"], "rejected")
    session.safe_send(CTRL, SHARE_REJECTED, {"filename": filename, "owner": share["owner"]})

    with server.lock:
        owner_session = server.online_users.get(share["owner"])
    if owner_session:
        owner_session.safe_send(
            CTRL,
            SHARE_REJECTED,
            {"filename": filename, "target_user": session.username},
        )
    server.log(f"[SHARE_REJECTED] {session.username} rejected {filename}")


def stream_file_to_client(server: Any, session: Any, file_row: dict) -> None:
    file_path = server.upload_dir / file_row["storage_name"]
    filename = file_row["filename"]
    size = int(file_row["size"])
    if not file_path.exists():
        send_error(session, "ERROR file not found")
        return

    sent = 0
    chunk_no = 0
    server.log(f"[DOWNLOAD] sending {filename} to {session.username}")
    try:
        with open(file_path, "rb") as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                chunk_no += 1
                sent += len(chunk)
                session.safe_send(
                    DATA,
                    FILE_CHUNK,
                    {
                        "filename": filename,
                        "owner": file_row["owner"],
                        "chunk_number": chunk_no,
                        "chunk_size": len(chunk),
                        "total_size": size,
                    },
                    chunk,
                )
        session.safe_send(DATA, END_FILE, {"filename": filename, "owner": file_row["owner"], "size": sent})
        server.log(f"[DOWNLOAD_END] {filename} -> {session.username} ({sent} bytes)")
    except Exception as exc:
        send_error(session, f"ERROR connection lost during transfer: {exc}")
