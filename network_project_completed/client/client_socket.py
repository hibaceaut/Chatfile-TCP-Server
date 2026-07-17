from __future__ import annotations
import socket
import threading
from pathlib import Path

from protocol import recv_frame, send_frame, ProtocolError
from shared.protocol_types import (
    CTRL,
    DATA,
    OK,
    ERROR,
    AUTH_SUCCESS,
    AUTH_FAILED,
    USER_LIST,
    FILE_LIST,
    SHARE_REQUEST,
    SHARE_ACCEPTED,
    SHARE_REJECTED,
    PONG,
    CHAT_FROM,
    FILE_CHUNK,
    END_FILE,
)
from file_transfer import DownloadState
from shared.utils import format_size, is_safe_filename


class ChatFileClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 5000):
        self.host = host
        self.port = port
        self.sock: socket.socket | None = None
        self.send_lock = threading.Lock()
        self.running = False
        self.download_dir = Path(__file__).resolve().parent / "downloads"
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.downloads: dict[str, DownloadState] = {}

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((self.host, self.port))
        self.running = True
        print(f"Connected to server at {self.host}:{self.port}")
        threading.Thread(target=self.receive_loop, daemon=True).start()

    def close(self) -> None:
        self.running = False
        try:
            if self.sock:
                self.sock.close()
        except Exception:
            pass

    def send_control(self, msg_type: str, data: dict | None = None) -> None:
        if not self.sock:
            raise RuntimeError("not connected")
        with self.send_lock:
            send_frame(self.sock, CTRL, msg_type, data or {})

    def send_data(self, msg_type: str, data: dict | None = None, payload: bytes = b"") -> None:
        if not self.sock:
            raise RuntimeError("not connected")
        with self.send_lock:
            send_frame(self.sock, DATA, msg_type, data or {}, payload)

    def receive_loop(self) -> None:
        assert self.sock is not None
        while self.running:
            try:
                frame = recv_frame(self.sock)
            except (ConnectionError, OSError):
                if self.running:
                    print("\nDisconnected from server.")
                self.running = False
                break
            except ProtocolError as exc:
                print(f"\nProtocol error: {exc}")
                continue

            self.handle_frame(frame)

    def handle_frame(self, frame: dict) -> None:
        channel = frame.get("channel")
        msg_type = frame.get("type")
        data = frame.get("data", {}) or {}
        payload = frame.get("payload", b"")

        if channel == CTRL:
            self.handle_control(msg_type, data)
        elif channel == DATA:
            self.handle_data(msg_type, data, payload)
        else:
            print(f"\nUnknown frame: {frame}")

    def handle_control(self, msg_type: str, data: dict) -> None:
        message = data.get("message")
        if msg_type in {OK, ERROR, AUTH_SUCCESS, AUTH_FAILED, PONG}:
            print(f"\n[{msg_type}] {message or data}")
        elif msg_type == USER_LIST:
            users = data.get("users", [])
            print("\nOnline users: " + (", ".join(users) if users else "empty"))
        elif msg_type == FILE_LIST:
            files = data.get("files", [])
            if not files:
                print("\nFILE_LIST empty")
            else:
                print("\nAccessible files:")
                for f in files:
                    print(f"  - {f['filename']} | owner={f['owner']} | {format_size(int(f['size']))} | access={f['access']}")
        elif msg_type == SHARE_REQUEST:
            owner = data.get("from")
            filename = data.get("filename")
            size = int(data.get("size", 0))
            print(f"\nSHARE_REQUEST from {owner}: {filename} ({format_size(size)})")
            print(f"Type: accept {filename}   or   reject {filename}")
        elif msg_type == SHARE_ACCEPTED:
            print(f"\n[SHARE_ACCEPTED] {data}")
        elif msg_type == SHARE_REJECTED:
            print(f"\n[SHARE_REJECTED] {data}")
        else:
            print(f"\n[{msg_type}] {data}")

    def handle_data(self, msg_type: str, data: dict, payload: bytes) -> None:
        if msg_type == CHAT_FROM:
            print(f"\nCHAT_FROM {data.get('from')}: {data.get('message')}")
        elif msg_type == FILE_CHUNK:
            self.handle_download_chunk(data, payload)
        elif msg_type == END_FILE:
            self.handle_download_end(data)
        else:
            print(f"\n[DATA {msg_type}] {data}")

    def handle_download_chunk(self, data: dict, payload: bytes) -> None:
        filename = str(data.get("filename", "download.bin"))
        if not is_safe_filename(filename):
            filename = "download.bin"
        total_size = int(data.get("total_size", 0))
        state = self.downloads.get(filename)
        if state is None:
            target_path = self.download_dir / filename
            if target_path.exists():
                stem, suffix = target_path.stem, target_path.suffix
                i = 1
                while True:
                    candidate = self.download_dir / f"{stem}_{i}{suffix}"
                    if not candidate.exists():
                        target_path = candidate
                        break
                    i += 1
            state = DownloadState(target_path, total_size)
            self.downloads[filename] = state
            print(f"\nDownloading {filename} to {target_path}")
        state.write(payload)
        if state.total_size:
            percent = int((state.received / state.total_size) * 100)
            print(f"Downloading {filename}: {percent}%", end="\r")

    def handle_download_end(self, data: dict) -> None:
        filename = str(data.get("filename", "download.bin"))
        state = self.downloads.pop(filename, None)
        if state:
            state.close()
            print(f"\nDownload complete: {state.path} ({state.received} bytes)")
        else:
            print(f"\nEND_FILE received for {filename}")
