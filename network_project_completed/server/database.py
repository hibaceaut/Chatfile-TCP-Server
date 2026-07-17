from __future__ import annotations
import hashlib
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class Database:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.init_db()

    def init_db(self) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    password_hash TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    storage_name TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY(owner) REFERENCES users(username)
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS shares (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_id INTEGER NOT NULL,
                    owner TEXT NOT NULL,
                    target_user TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    FOREIGN KEY(file_id) REFERENCES files(id),
                    UNIQUE(file_id, target_user)
                )
                """
            )

    @staticmethod
    def hash_password(password: str) -> str:
        return hashlib.sha256(password.encode("utf-8")).hexdigest()

    def create_user(self, username: str, password: str) -> tuple[bool, str]:
        if not username or not password:
            return False, "ERROR invalid username or password"
        with self.lock, self.conn:
            existing = self.conn.execute(
                "SELECT username FROM users WHERE username=?", (username,)
            ).fetchone()
            if existing:
                return False, "ERROR username already exists"
            self.conn.execute(
                "INSERT INTO users(username, password_hash, created_at) VALUES(?,?,?)",
                (username, self.hash_password(password), time.time()),
            )
        return True, "OK"

    def user_exists(self, username: str) -> bool:
        with self.lock:
            row = self.conn.execute(
                "SELECT username FROM users WHERE username=?", (username,)
            ).fetchone()
            return row is not None

    def verify_user(self, username: str, password: str) -> bool:
        with self.lock:
            row = self.conn.execute(
                "SELECT password_hash FROM users WHERE username=?", (username,)
            ).fetchone()
            return bool(row and row["password_hash"] == self.hash_password(password))

    def add_file(self, owner: str, filename: str, storage_name: str, size: int) -> int:
        with self.lock, self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO files(owner, filename, storage_name, size, created_at)
                VALUES(?,?,?,?,?)
                """,
                (owner, filename, storage_name, size, time.time()),
            )
            return int(cur.lastrowid)

    def get_owned_file(self, owner: str, filename: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute(
                """
                SELECT * FROM files
                WHERE owner=? AND filename=?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (owner, filename),
            ).fetchone()
            return dict(row) if row else None

    def list_files_for_user(self, username: str) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                """
                SELECT id, owner, filename, size, created_at, 'owner' AS access
                FROM files
                WHERE owner=?
                UNION ALL
                SELECT f.id, f.owner, f.filename, f.size, f.created_at, 'shared' AS access
                FROM shares s
                JOIN files f ON f.id=s.file_id
                WHERE s.target_user=? AND s.status='accepted'
                ORDER BY created_at DESC
                """,
                (username, username),
            ).fetchall()
            return [dict(r) for r in rows]

    def create_or_update_share(self, file_id: int, owner: str, target_user: str, status: str = "pending") -> None:
        now = time.time()
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO shares(file_id, owner, target_user, status, created_at, updated_at)
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(file_id, target_user) DO UPDATE SET
                    status=excluded.status,
                    updated_at=excluded.updated_at
                """,
                (file_id, owner, target_user, status, now, now),
            )

    def update_share_status(self, share_id: int, status: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "UPDATE shares SET status=?, updated_at=? WHERE id=?",
                (status, time.time(), share_id),
            )

    def get_pending_share(self, target_user: str, filename: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute(
                """
                SELECT s.id AS share_id, s.file_id, s.owner, s.target_user, s.status,
                       f.filename, f.storage_name, f.size
                FROM shares s
                JOIN files f ON f.id=s.file_id
                WHERE s.target_user=? AND f.filename=? AND s.status='pending'
                ORDER BY s.created_at DESC
                LIMIT 1
                """,
                (target_user, filename),
            ).fetchone()
            return dict(row) if row else None
