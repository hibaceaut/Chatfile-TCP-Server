from __future__ import annotations
import shlex
from pathlib import Path
from typing import Optional

from shared.protocol_types import (
    REGISTER,
    LOGIN,
    LOGOUT,
    EXIT,
    LIST_USERS,
    LIST_FILES,
    SHARE,
    ACCEPT_FILE,
    REJECT_FILE,
    PING,
    HELP,
    STATUS,
    CHAT,
)
from file_transfer import send_file_upload

HELP_TEXT = """
Commands:
  register <username> <password>
  login <username> <password>
  logout
  users
  files
  chat <username|all> <message>
  upload <path_to_file>
  share <filename> <target_user>
  accept <filename>
  reject <filename>
  status
  ping
  help
  exit
""".strip()


def print_help() -> None:
    print(HELP_TEXT)


def handle_command(client, line: str) -> bool:
    """Return False when the UI should exit."""
    line = line.strip()
    if not line:
        return True

    try:
        parts = shlex.split(line)
    except ValueError as exc:
        print(f"Invalid command: {exc}")
        return True

    command = parts[0].lower()

    try:
        if command == "register" and len(parts) == 3:
            client.send_control(REGISTER, {"username": parts[1], "password": parts[2]})
        elif command == "login" and len(parts) == 3:
            client.send_control(LOGIN, {"username": parts[1], "password": parts[2]})
        elif command == "logout" and len(parts) == 1:
            client.send_control(LOGOUT)
        elif command in {"users", "list_users"} and len(parts) == 1:
            client.send_control(LIST_USERS)
        elif command in {"files", "list_files"} and len(parts) == 1:
            client.send_control(LIST_FILES)
        elif command == "chat" and len(parts) >= 3:
            target = parts[1]
            message = " ".join(parts[2:])
            client.send_data(CHAT, {"target": target, "message": message})
        elif command == "upload" and len(parts) == 2:
            send_file_upload(client, Path(parts[1]))
        elif command == "share" and len(parts) == 3:
            client.send_control(SHARE, {"filename": parts[1], "target_user": parts[2]})
        elif command == "accept" and len(parts) == 2:
            client.send_control(ACCEPT_FILE, {"filename": parts[1]})
        elif command == "reject" and len(parts) == 2:
            client.send_control(REJECT_FILE, {"filename": parts[1]})
        elif command == "status" and len(parts) == 1:
            client.send_control(STATUS)
        elif command == "ping" and len(parts) == 1:
            client.send_control(PING)
        elif command == "help" and len(parts) == 1:
            print_help()
            client.send_control(HELP)
        elif command == "exit" and len(parts) == 1:
            client.send_control(EXIT)
            return False
        else:
            print("Invalid command or wrong arguments. Type: help")
    except (BrokenPipeError, OSError, RuntimeError) as exc:
        print(f"Connection error: {exc}")
        return False

    return True
