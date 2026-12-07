"""身份、权限、会话持久化。"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_learning import data
from agent_learning.config import ARTIFACTS_DIR

DB_PATH = ARTIFACTS_DIR / "platform.db"
TRACE_DIR = ARTIFACTS_DIR / "traces"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# 身份与权限
# ---------------------------------------------------------------------------

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "customer_service": {"chat:ecom", "kb:read", "eval:read", "trace:read", "session:write"},
    "ops_oncall": {"chat:ops", "kb:read", "eval:read", "trace:read", "session:write"},
    "ops_admin": {
        "chat:ecom",
        "chat:ops",
        "kb:read",
        "eval:read",
        "eval:run",
        "trace:read",
        "approval:act",
        "task:write",
        "session:write",
    },
    "finance_manager": {
        "chat:ecom",
        "kb:read",
        "eval:read",
        "trace:read",
        "approval:act",
        "session:write",
    },
    "auditor": {"kb:read", "eval:read", "trace:read", "session:write"},
}

SCENARIO_PERMISSION = {"ecom": "chat:ecom", "ops": "chat:ops"}


@dataclass(frozen=True)
class User:
    user_id: str
    name: str
    role: str
    tenant: str
    permissions: frozenset[str] = field(default_factory=frozenset)

    def can(self, permission: str) -> bool:
        return permission in self.permissions


def resolve_user(user_id: str | None) -> User | None:
    user_id = (user_id or "U-1001").strip()
    for row in data.policies()["users"]:
        if row["user_id"] == user_id:
            perms = ROLE_PERMISSIONS.get(row["role"], set())
            return User(
                user_id=row["user_id"],
                name=row["name"],
                role=row["role"],
                tenant=row["tenant"],
                permissions=frozenset(perms),
            )
    return None


# ---------------------------------------------------------------------------
# 存储
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY, thread_id TEXT, scenario TEXT, title TEXT, user_id TEXT,
    status TEXT, created_at TEXT, updated_at TEXT, run_id TEXT, messages TEXT, pending_approval TEXT
);
CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY, session_id TEXT, thread_id TEXT, scenario TEXT,
    payload TEXT, status TEXT, created_at TEXT, decided_at TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS traces (
    run_id TEXT PRIMARY KEY, session_id TEXT, payload TEXT, created_at TEXT
);
"""


class Store:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        TRACE_DIR.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._lock = threading.RLock()

    # -- session ---------------------------------------------------------
    def create_session(self, scenario: str, title: str | None, user_id: str) -> dict[str, Any]:
        session_id = f"S-{uuid.uuid4().hex[:8]}"
        payload = {
            "session_id": session_id,
            "thread_id": f"T-{uuid.uuid4().hex[:8]}",
            "scenario": scenario,
            "title": title or ("订单异常处理" if scenario == "ecom" else "运维事件处置"),
            "user_id": user_id,
            "status": "OPEN",
            "created_at": now(),
            "updated_at": now(),
            "run_id": None,
            "messages": [],
            "pending_approval": None,
        }
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO sessions (session_id, thread_id, scenario, title, user_id, status, created_at, updated_at, run_id, messages, pending_approval)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    payload["session_id"],
                    payload["thread_id"],
                    scenario,
                    payload["title"],
                    user_id,
                    "OPEN",
                    payload["created_at"],
                    payload["updated_at"],
                    None,
                    "[]",
                    None,
                ),
            )
        return payload

    def list_sessions(self, user_id: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM sessions"
        params: tuple[Any, ...] = ()
        if user_id:
            sql += " WHERE user_id = ?"
            params = (user_id,)
        sql += " ORDER BY updated_at DESC LIMIT 50"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_session(row) for row in rows]

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
        return self._row_to_session(row) if row else None

    def _row_to_session(self, row: sqlite3.Row) -> dict[str, Any]:
        payload = dict(row)
        payload["messages"] = json.loads(payload.get("messages") or "[]")
        payload["pending_approval"] = json.loads(payload["pending_approval"]) if payload.get("pending_approval") else None
        return payload

    def update_session(self, session_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = now()
        columns = ", ".join(f"{key} = ?" for key in fields)
        values = [json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for v in fields.values()]
        with self._lock, self._conn:
            self._conn.execute(f"UPDATE sessions SET {columns} WHERE session_id = ?", (*values, session_id))

    def append_message(self, session_id: str, message: dict[str, Any]) -> None:
        session = self.get_session(session_id)
        if not session:
            return
        messages = session["messages"]
        message.setdefault("at", now())
        messages.append(message)
        self.update_session(session_id, messages=messages)

    def delete_session(self, session_id: str) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
        return cur.rowcount > 0

    # -- approval --------------------------------------------------------
    def create_approval(
        self, session_id: str, thread_id: str, scenario: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        approval_id = f"AP-{uuid.uuid4().hex[:8]}"
        record = {
            "approval_id": approval_id,
            "session_id": session_id,
            "thread_id": thread_id,
            "scenario": scenario,
            "payload": payload,
            "status": "PENDING",
            "created_at": now(),
        }
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO approvals (approval_id, session_id, thread_id, scenario, payload, status, created_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (
                    approval_id,
                    session_id,
                    thread_id,
                    scenario,
                    json.dumps(payload, ensure_ascii=False),
                    "PENDING",
                    record["created_at"],
                ),
            )
        self.update_session(session_id, pending_approval=record)
        return record

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)).fetchone()
        if not row:
            return None
        record = dict(row)
        record["payload"] = json.loads(record["payload"])
        return record

    def decide_approval(self, approval_id: str, status: str, note: str = "") -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE approvals SET status = ?, decided_at = ?, note = ? WHERE approval_id = ?",
                (status, now(), note, approval_id),
            )
        record = self.get_approval(approval_id)
        if record:
            self.update_session(record["session_id"], pending_approval=None, status=status)

    # -- trace -----------------------------------------------------------
    def save_trace(self, run_id: str, session_id: str, payload: dict[str, Any]) -> None:
        path = TRACE_DIR / f"{run_id}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO traces (run_id, session_id, payload, created_at) VALUES (?,?,?,?)",
                (run_id, session_id, json.dumps(payload, ensure_ascii=False), now()),
            )

    def get_trace(self, run_id: str) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM traces WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            return None
        return json.loads(row["payload"])


store = Store()
