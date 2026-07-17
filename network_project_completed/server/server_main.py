from __future__ import annotations
import socket
import sys
import threading
from pathlib import Path

CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent
for p in (str(CURRENT_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from database import Database
from client_handler import handle_client

HOST = "127.0.0.1"
PORT = 5000


class ChatFileServer:
    def __init__(self, host: str = HOST, port: int = PORT):
        self.host = host
        self.port = port
        self.root_dir = ROOT_DIR
        self.storage_dir = self.root_dir / "storage"
        self.upload_dir = self.storage_dir / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.db = Database(self.storage_dir / "metadata.db")
        self.online_users: dict[str, object] = {}
        self.lock = threading.RLock()
        self.running = True

    def log(self, message: str) -> None:
        print(message, flush=True)

    def start(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_socket:
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.bind((self.host, self.port))
            server_socket.listen(20)
            self.log(f"Server is listening on {self.host}:{self.port}")
            self.log("Press Ctrl+C to stop the server.")

            while self.running:
                try:
                    conn, addr = server_socket.accept()
                except KeyboardInterrupt:
                    self.log("\nServer stopping...")
                    break
                thread = threading.Thread(target=handle_client, args=(self, conn, addr), daemon=True)
                thread.start()


def main() -> None:
    ChatFileServer().start()


if __name__ == "__main__":
    main()
