# Multi-user Chat + File Sharing with Shadow Control Channel

This is a Python socket-programming project implementing a multi-user client/server chat and file-sharing system.

## Features

- One TCP socket per client/server connection
- Shadow Control Channel: `CTRL` and `DATA` messages are logically separated by frame headers on the same socket
- Register and login
- Multiple simultaneous clients using threads
- Online user list
- Direct chat and broadcast chat
- Upload files to server in chunks
- List accessible files
- Share uploaded files with another online user
- Accept or reject file-sharing request
- Transfer shared file in chunks
- Error handling for invalid login, duplicate users, offline targets, invalid files, disconnects, and incomplete transfers

## How the protocol works

Every frame uses this binary format:

```text
[4-byte header length][JSON header][payload bytes]
```

Example JSON header:

```json
{
  "channel": "CTRL",
  "type": "LOGIN",
  "payload_length": 0,
  "data": {"username": "arvin", "password": "1234"}
}
```

Example file chunk frame:

```json
{
  "channel": "DATA",
  "type": "FILE_CHUNK",
  "payload_length": 1024,
  "data": {"filename": "report.pdf", "chunk_number": 1, "chunk_size": 1024}
}
```

The binary payload follows the JSON header. This is why the program can send both control messages and real file bytes using the same socket.

## Run instructions

Open terminal 1 from the project root:

```bash
python server/server_main.py
```

Open terminal 2:

```bash
python client/client_main.py
```

Open terminal 3:

```bash
python client/client_main.py
```

## Demo commands

Client A:

```text
register arvin 1234
login arvin 1234
```

Client B:

```text
register moein 5678
login moein 5678
```

Client A:

```text
users
chat moein hello moein
upload docs/sample.txt
share sample.txt moein
```

Client B:

```text
accept sample.txt
files
```

Downloaded files are saved in:

```text
client/downloads/
```

## Folder structure

```text
network_project_completed/
├── client/
│   ├── client_main.py
│   ├── client_socket.py
│   ├── client_ui.py
│   ├── file_transfer.py
│   └── protocol.py
├── server/
│   ├── server_main.py
│   ├── client_handler.py
│   ├── database.py
│   ├── auth_manager.py
│   ├── chat_manager.py
│   ├── file_manager.py
│   └── protocol.py
├── shared/
│   ├── protocol_types.py
│   └── utils.py
├── storage/
│   └── uploads/
└── docs/
```
