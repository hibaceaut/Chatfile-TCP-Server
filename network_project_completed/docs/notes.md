# Project Notes

## Required features implemented

- Client/server socket communication
- Multi-client handling with threads
- Register/login/logout
- Online user tracking
- List online users
- Chat between users
- Upload file in chunks
- List accessible files
- Share file with another online user
- Accept/reject shared file
- Download accepted file in chunks
- Shadow Control Channel on the same socket
- Error handling and disconnect cleanup

## Shadow Control Channel explanation

The program does not create a separate socket for control messages. Each client has only one TCP connection to the server.

Messages are separated logically using the `channel` field in the JSON frame header:

- `CTRL`: REGISTER, LOGIN, LOGOUT, LIST_USERS, LIST_FILES, SHARE, ACCEPT_FILE, REJECT_FILE, EXIT
- `DATA`: CHAT, FILE_CHUNK, END_FILE

Every frame also includes `type` and `payload_length`. The receiver first reads the header length, then reads the full JSON header, then reads exactly `payload_length` bytes. This avoids the common `recv(1024)` partial-message bug.
