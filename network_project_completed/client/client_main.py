from __future__ import annotations
import sys
from pathlib import Path


CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent
for p in (str(CURRENT_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from client_socket import ChatFileClient
from client_ui import handle_command, print_help

HOST = "127.0.0.1"
PORT = 5000


def main() -> None:
    client = ChatFileClient(HOST, PORT)
    try:
        client.connect()
    except ConnectionRefusedError:
        print("Could not connect. Start the server first: python server/server_main.py")
        return

    print_help()
    try:
        while client.running:
            try:
                line = input("\n> ")
            except EOFError:
                break
            keep_running = handle_command(client, line)
            if not keep_running:
                break
    except KeyboardInterrupt:
        print("\nClosing client...")
    finally:
        client.close()


if __name__ == "__main__":
    main()
