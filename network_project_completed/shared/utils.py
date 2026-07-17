from pathlib import Path
import re

SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._ -]+$")


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def is_safe_filename(filename: str) -> bool:
    if not filename or filename != Path(filename).name:
        return False
    if filename in {".", ".."}:
        return False
    return bool(SAFE_FILENAME_RE.match(filename))


def format_size(num_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if num_bytes < 1024:
            return f"{num_bytes:.0f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} TB"
