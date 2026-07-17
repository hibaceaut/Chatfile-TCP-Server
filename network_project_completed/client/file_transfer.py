from __future__ import annotations
from pathlib import Path
from shared.protocol_types import DATA, FILE_CHUNK, END_FILE, CHUNK_SIZE
from shared.utils import is_safe_filename


class DownloadState:
    def __init__(self, path: Path, total_size: int):
        self.path = path
        self.total_size = total_size
        self.received = 0
        self.file = open(path, "wb")

    def write(self, chunk: bytes) -> None:
        self.file.write(chunk)
        self.received += len(chunk)

    def close(self) -> None:
        try:
            self.file.close()
        except Exception:
            pass


def send_file_upload(client, file_path: str | Path) -> None:
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        print("ERROR file not found")
        return

    filename = path.name
    if not is_safe_filename(filename):
        print("ERROR invalid filename")
        return

    filesize = path.stat().st_size
    if filesize <= 0:
        print("ERROR invalid filesize")
        return

    client.send_control("UPLOAD", {"filename": filename, "filesize": filesize})

    sent = 0
    chunk_no = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            chunk_no += 1
            sent += len(chunk)
            client.send_data(
                "FILE_CHUNK",
                {
                    "filename": filename,
                    "chunk_number": chunk_no,
                    "chunk_size": len(chunk),
                    "total_size": filesize,
                },
                chunk,
            )
            percent = int((sent / filesize) * 100)
            print(f"Uploading {filename}: {percent}%", end="\r")

    client.send_data("END_FILE", {"filename": filename, "size": sent})
    print(f"Uploading {filename}: 100%")
