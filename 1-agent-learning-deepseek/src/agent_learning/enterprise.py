"""企业级工程能力：权限、审批、重试、熔断、幂等、密钥、PII、长任务、指标。

这些能力是「Demo」与「生产」的分水岭，第 4 章会逐一拆开讲，
综合案例则把它们组装成一个可运行的 Agent 平台。
"""

from __future__ import annotations

import json
import os
import random
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Sequence

from agent_learning import data

# ---------------------------------------------------------------------------
# 当前操作人（请求上下文 → 工具层，等价于生产里的 SecurityContext）
# ---------------------------------------------------------------------------

_CURRENT_ACTOR: ContextVar[str] = ContextVar("agent_learning_actor", default="")
_GLOBAL_ACTOR: dict[str, str | None] = {"actor": None}


def set_actor(actor: str | None) -> None:
    """设置进程级身份（Web 服务/线程池场景用；Notebook 用 ``actor_context``）。"""
    _GLOBAL_ACTOR["actor"] = actor


@contextmanager
def global_actor(actor: str) -> Iterator[str]:
    """进程级身份作用域：覆盖 LangGraph 内部线程池执行工具的场景。"""
    previous = _GLOBAL_ACTOR["actor"]
    _GLOBAL_ACTOR["actor"] = actor
    try:
        yield actor
    finally:
        _GLOBAL_ACTOR["actor"] = previous


def current_actor() -> str:
    return _CURRENT_ACTOR.get() or _GLOBAL_ACTOR["actor"] or "agent"


@contextmanager
def actor_context(actor: str) -> Iterator[str]:
    """``with actor_context("U-1001"):`` 之后，工具权限判定就用这个身份。"""
    token = _CURRENT_ACTOR.set(actor)
    try:
        yield actor
    finally:
        _CURRENT_ACTOR.reset(token)

# ---------------------------------------------------------------------------
# 权限与审批
# ---------------------------------------------------------------------------

READ_ONLY_TOOL_NAMES = {
    "query_order",
    "query_inventory",
    "query_production",
    "search_knowledge",
    "query_service",
    "query_alerts",
    "run_diagnostic",
    "query_cost",
    "read_audit_log",
}

DANGEROUS_TOOL_NAMES = {
    "refund_order",
    "restart_service",
    "rollback_deploy",
    "write_back_erp",
    "create_reship",
    "update_order_schedule",
    "notify_customer",
    "create_incident",
    "page_oncall",
}


class ApprovalRequired(Exception):
    """需要人工审批：由 Agent Runtime 转成 interrupt / 审批单，而不是直接执行。"""

    def __init__(
        self,
        tool_name: str,
        *,
        action: str | None = None,
        amount: float | None = None,
        approver_role: str | None = None,
        detail: str = "",
        payload: dict[str, Any] | None = None,
    ) -> None:
        self.tool_name = tool_name
        self.action = action or tool_name
        self.amount = amount
        self.approver_role = approver_role
        self.detail = detail
        self.payload = payload or {}
        super().__init__(f"{tool_name} 需要 {approver_role or '人工'} 审批：{detail}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "approval_required",
            "tool": self.tool_name,
            "action": self.action,
            "amount": self.amount,
            "approver_role": self.approver_role,
            "detail": self.detail,
            "payload": self.payload,
        }


def resolve_role(actor: str) -> str:
    """actor 可以是 user_id、角色名或 agent 服务账号。"""
    policies = data.policies()
    for user in policies["users"]:
        if user["user_id"] == actor:
            return user["role"]
    if actor in policies["roles"]:
        return actor
    return "agent_service"


def _role_policy(role: str) -> dict[str, Any]:
    policies = data.policies()
    if role == "agent_service":
        return {
            "description": "Agent 服务账号：只读可用，写操作一律转审批",
            "allow": sorted(READ_ONLY_TOOL_NAMES),
            "deny": [],
        }
    return policies["roles"].get(role, {"allow": [], "deny": []})


def _approval_rule(tool_name: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    rules = data.policies()["approval_rules"].get(tool_name, [])
    if not rules:
        return None
    if tool_name == "refund_order":
        amount = float(payload.get("amount") or 0)
        for rule in rules:
            limit = rule.get("max_amount")
            if limit is None or amount <= float(limit):
                return rule
        return rules[-1]
    return rules[0]


def check_tool_permission(actor: str, tool_name: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """权限判定：allowed / needs_approval / denied 三态。"""
    payload = payload or {}
    role = resolve_role(actor)
    policy = _role_policy(role)

    if tool_name in (policy.get("deny") or []):
        return {
            "allowed": False,
            "needs_approval": False,
            "role": role,
            "reason": f"角色 {role} 被显式禁止调用 {tool_name}",
            "approver_role": None,
        }

    rule = _approval_rule(tool_name, payload)
    approver = (rule or {}).get("approver_role")

    if tool_name in (policy.get("allow") or []):
        if tool_name in READ_ONLY_TOOL_NAMES:
            return {"allowed": True, "needs_approval": False, "role": role, "reason": "只读操作", "approver_role": None}
        if tool_name not in DANGEROUS_TOOL_NAMES:
            return {"allowed": True, "needs_approval": False, "role": role, "reason": "白名单内操作", "approver_role": None}
        if approver is None or approver == role:
            return {"allowed": True, "needs_approval": False, "role": role, "reason": "审批人=操作人角色，直接放行", "approver_role": approver}
        return {
            "allowed": True,
            "needs_approval": True,
            "role": role,
            "reason": f"{tool_name} 需要 {approver} 审批",
            "approver_role": approver,
        }

    # 未在 allow 中：只读放行；写操作若审批人就是本角色，视为有权限
    if tool_name in READ_ONLY_TOOL_NAMES:
        return {"allowed": True, "needs_approval": False, "role": role, "reason": "只读操作默认放行", "approver_role": None}
    if approver is not None and approver == role:
        return {
            "allowed": True,
            "needs_approval": False,
            "role": role,
            "reason": f"{tool_name} 的审批人角色即为 {role}，视为有权限",
            "approver_role": approver,
        }
    return {
        "allowed": True,
        "needs_approval": True,
        "role": role,
        "reason": f"角色 {role} 未显式授权 {tool_name}，需 {approver or '人工'} 审批",
        "approver_role": approver,
    }


# ---------------------------------------------------------------------------
# 失败注入 & 重试 / 超时 / 熔断
# ---------------------------------------------------------------------------


class TransientError(RuntimeError):
    """可重试的瞬时错误（网络抖动、限流、连接池忙）。"""


class PermanentError(RuntimeError):
    """不可重试的永久错误（参数错、权限拒绝）。"""


@dataclass
class FlakyService:
    """可控失败率的假服务，用于演示重试 / 熔断 / 降级。"""

    name: str = "erp-api"
    failure_rate: float = 0.5
    latency_ms: float = 5.0
    seed: int = 7
    calls: int = 0
    _rng: random.Random = field(default_factory=random.Random)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def call(self, payload: str = "") -> dict[str, Any]:
        self.calls += 1
        time.sleep(self.latency_ms / 1000)
        if self._rng.random() < self.failure_rate:
            raise TransientError(f"{self.name} 超时（第 {self.calls} 次调用）")
        return {"service": self.name, "ok": True, "calls": self.calls, "payload": payload}


def retry_call(
    fn: Callable[[], Any],
    *,
    attempts: int = 3,
    base_delay: float = 0.05,
    max_delay: float = 1.0,
    jitter: float = 0.0,
    retry_on: type[BaseException] | tuple[type[BaseException], ...] = TransientError,
) -> tuple[Any, int]:
    """指数退避重试，返回 (结果, 实际尝试次数)。"""
    last_exc: BaseException | None = None
    for attempt in range(1, attempts + 1):
        try:
            return fn(), attempt
        except retry_on as exc:  # noqa: PERF203
            last_exc = exc
            if attempt == attempts:
                break
            delay = min(base_delay * (2 ** (attempt - 1)), max_delay)
            if jitter:
                delay += random.uniform(0, jitter)
            time.sleep(delay)
    raise last_exc  # type: ignore[misc]


def run_with_timeout(fn: Callable[[], Any], seconds: float = 1.0) -> dict[str, Any]:
    """跨平台超时（线程实现，避免 Windows 上没有 signal.alarm）。"""
    from concurrent.futures import ThreadPoolExecutor
    from concurrent.futures import TimeoutError as FutureTimeout

    start = time.monotonic()
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        future = pool.submit(fn)
        try:
            value = future.result(timeout=seconds)
            return {
                "ok": True,
                "value": value,
                "elapsed": round(time.monotonic() - start, 3),
                "timed_out": False,
            }
        except FutureTimeout:
            return {
                "ok": False,
                "value": None,
                "elapsed": round(time.monotonic() - start, 3),
                "timed_out": True,
            }
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


class CircuitBreaker:
    """三态熔断器：closed → open → half_open。"""

    def __init__(
        self,
        name: str = "default",
        failure_threshold: int = 3,
        recovery_timeout: float = 1.0,
        half_open_max_calls: int = 1,
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.state = "closed"
        self.failures = 0
        self.opened_at = 0.0
        self.half_open_calls = 0
        self.trips = 0

    def _maybe_half_open(self) -> None:
        if self.state == "open" and time.monotonic() - self.opened_at >= self.recovery_timeout:
            self.state = "half_open"
            self.half_open_calls = 0

    def call(self, fn: Callable[[], Any]) -> Any:
        self._maybe_half_open()
        if self.state == "open":
            raise TransientError(f"熔断器 {self.name} 处于 open，快速失败")
        if self.state == "half_open":
            self.half_open_calls += 1
            if self.half_open_calls > self.half_open_max_calls:
                raise TransientError(f"熔断器 {self.name} 处于 half_open，限制探针流量")
        try:
            result = fn()
        except Exception:
            self.failures += 1
            if self.state == "half_open" or self.failures >= self.failure_threshold:
                self.state = "open"
                self.opened_at = time.monotonic()
                self.trips += 1
            raise
        else:
            if self.state == "half_open":
                self.state = "closed"
            self.failures = 0
            return result

    def snapshot(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "state": self.state,
            "failures": self.failures,
            "trips": self.trips,
        }


@dataclass
class FallbackChain:
    """按顺序尝试多个实现，全部失败才抛错（模型 fallback / 接口降级）。"""

    name: str = "chain"
    attempts: list[dict[str, Any]] = field(default_factory=list)

    def run(self, fn_factory: Callable[[str], Callable[[], Any]], targets: Sequence[str]) -> dict[str, Any]:
        errors = []
        for target in targets:
            try:
                value = fn_factory(target)()
                return {"ok": True, "target": target, "value": value, "errors": errors}
            except Exception as exc:  # noqa: BLE001
                errors.append({"target": target, "error": str(exc)})
        return {"ok": False, "target": None, "errors": errors}


# ---------------------------------------------------------------------------
# 幂等
# ---------------------------------------------------------------------------


class IdempotencyStore:
    """基于 SQLite 的幂等键存储：同一个 key 只执行一次。"""

    def __init__(self, conn: sqlite3.Connection | None = None) -> None:
        self._conn = conn or data.connect()
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        row = self._conn.execute("SELECT result FROM idempotency WHERE key = ?", (key,)).fetchone()
        return json.loads(row["result"]) if row else None

    def put(self, key: str, action: str, result: Any) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO idempotency (key, action, result, created_at) VALUES (?,?,?,?)",
                (key, action, json.dumps(result, ensure_ascii=False, default=str), datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")),
            )

    def run_once(self, key: str, action: str, fn: Callable[[], Any]) -> dict[str, Any]:
        cached = self.get(key)
        if cached is not None:
            return {"cached": True, "result": cached, "key": key}
        result = fn()
        self.put(key, action, result)
        return {"cached": False, "result": result, "key": key}


# ---------------------------------------------------------------------------
# 密钥与脱敏
# ---------------------------------------------------------------------------


class SecretProvider:
    """从环境变量 / 本地文件读取密钥，日志只输出掩码。"""

    def __init__(self, source: Path | None = None) -> None:
        self.source = source
        self._cache: dict[str, str] = {}

    def get(self, name: str, default: str | None = None) -> str | None:
        if name in self._cache:
            return self._cache[name]
        value = os.getenv(name)
        if value is None and self.source and self.source.exists():
            payload = json.loads(self.source.read_text(encoding="utf-8"))
            value = payload.get(name)
        if value is not None:
            self._cache[name] = value
        return value if value is not None else default

    def require(self, name: str) -> str:
        value = self.get(name)
        if not value:
            raise KeyError(f"缺少必需密钥：{name}（请写入环境变量或 .secrets.json）")
        return value

    @staticmethod
    def mask(value: str | None, keep: int = 4) -> str:
        if not value:
            return "<empty>"
        if len(value) <= keep * 2:
            return "*" * len(value)
        return f"{value[:keep]}{'*' * (len(value) - keep * 2)}{value[-keep:]}"


_PII_PATTERNS = {
    "phone": re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "id_card": re.compile(r"(?<!\d)(\d{6})(\d{8})(\d{3}[\dXx])(?!\d)"),
    "bank_card": re.compile(r"(?<!\d)(\d{4})\d{10,15}(\d{4})(?!\d)"),
}


class PIIRedactor:
    """正则脱敏：手机号、邮箱、身份证、银行卡。生产可换成 Presidio。"""

    def __init__(self, enabled: Iterable[str] | None = None) -> None:
        self.enabled = list(enabled or _PII_PATTERNS)

    def redact(self, text: str) -> str:
        out = text
        if "phone" in self.enabled:
            out = _PII_PATTERNS["phone"].sub(lambda m: f"{m.group(1)[:3]}****{m.group(1)[-4:]}", out)
        if "email" in self.enabled:
            out = _PII_PATTERNS["email"].sub(lambda m: m.group(0).split("@")[0][:2] + "***@" + m.group(0).split("@")[1], out)
        if "id_card" in self.enabled:
            out = _PII_PATTERNS["id_card"].sub(lambda m: f"{m.group(1)}********{m.group(3)[-4:]}", out)
        if "bank_card" in self.enabled:
            out = _PII_PATTERNS["bank_card"].sub(lambda m: f"{m.group(1)} **** **** {m.group(2)}", out)
        return out

    def find(self, text: str) -> dict[str, int]:
        return {name: len(pattern.findall(text)) for name, pattern in _PII_PATTERNS.items() if name in self.enabled}


# ---------------------------------------------------------------------------
# 长任务队列（可持久化、可恢复）
# ---------------------------------------------------------------------------

TASK_SCHEMA = """
CREATE TABLE IF NOT EXISTS async_tasks (
    task_id TEXT PRIMARY KEY, kind TEXT, payload TEXT, status TEXT, attempts INTEGER,
    result TEXT, created_at TEXT, updated_at TEXT
);
"""


class DurableTaskQueue:
    """SQLite 持久化任务队列：进程挂了以后任务还在，重启可继续。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (data.ARTIFACTS_DIR / "tasks.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(TASK_SCHEMA)

    def enqueue(self, kind: str, payload: dict[str, Any], task_id: str | None = None) -> str:
        task_id = task_id or f"T-{int(time.time() * 1000)}-{random.randint(1000, 9999)}"
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO async_tasks (task_id, kind, payload, status, attempts, result, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (task_id, kind, json.dumps(payload, ensure_ascii=False), "PENDING", 0, None, now, now),
            )
        return task_id

    def claim_next(self, kinds: Sequence[str] | None = None) -> dict[str, Any] | None:
        kinds = list(kinds or [])
        sql = "SELECT * FROM async_tasks WHERE status = 'PENDING'"
        params: list[Any] = []
        if kinds:
            sql += f" AND kind IN ({','.join('?' * len(kinds))})"
            params += kinds
        sql += " ORDER BY created_at LIMIT 1"
        row = self._conn.execute(sql, params).fetchone()
        if not row:
            return None
        task = dict(row)
        with self._conn:
            self._conn.execute(
                "UPDATE async_tasks SET status='RUNNING', attempts=attempts+1, updated_at=? WHERE task_id=?",
                (datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"), task["task_id"]),
            )
        task["payload"] = json.loads(task["payload"])
        return task

    def complete(self, task_id: str, result: Any) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE async_tasks SET status='DONE', result=?, updated_at=? WHERE task_id=?",
                (json.dumps(result, ensure_ascii=False, default=str), datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"), task_id),
            )

    def fail(self, task_id: str, error: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE async_tasks SET status='FAILED', result=?, updated_at=? WHERE task_id=?",
                (json.dumps({"error": error}, ensure_ascii=False), datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"), task_id),
            )

    def recover_stale(self) -> int:
        """把 RUNNING 但超时的任务重新置为 PENDING（崩溃恢复）。"""
        with self._conn:
            cur = self._conn.execute("UPDATE async_tasks SET status='PENDING' WHERE status='RUNNING'")
        return cur.rowcount

    def stats(self) -> dict[str, int]:
        rows = self._conn.execute("SELECT status, COUNT(*) AS n FROM async_tasks GROUP BY status").fetchall()
        return {row["status"]: row["n"] for row in rows}

    def run_worker(self, handler: Callable[[dict[str, Any]], Any], max_tasks: int = 10) -> list[dict[str, Any]]:
        processed = []
        for _ in range(max_tasks):
            task = self.claim_next()
            if not task:
                break
            try:
                result = handler(task)
                self.complete(task["task_id"], result)
                processed.append({"task_id": task["task_id"], "status": "DONE", "result": result})
            except Exception as exc:  # noqa: BLE001
                self.fail(task["task_id"], str(exc))
                processed.append({"task_id": task["task_id"], "status": "FAILED", "error": str(exc)})
        return processed


# ---------------------------------------------------------------------------
# 指标
# ---------------------------------------------------------------------------


class Metrics:
    """极简指标收集器：计数器 + 直方图 + Prometheus 文本导出。"""

    def __init__(self) -> None:
        self.counters: dict[str, int] = {}
        self.histograms: dict[str, list[float]] = {}

    def incr(self, name: str, value: int = 1) -> None:
        self.counters[name] = self.counters.get(name, 0) + value

    def observe(self, name: str, value: float) -> None:
        self.histograms.setdefault(name, []).append(value)

    def percentile(self, name: str, p: float) -> float:
        values = sorted(self.histograms.get(name, []))
        if not values:
            return 0.0
        idx = min(int(round((p / 100) * (len(values) - 1))), len(values) - 1)
        return values[idx]

    def summary(self, name: str) -> dict[str, float]:
        values = self.histograms.get(name, [])
        if not values:
            return {"count": 0}
        return {
            "count": len(values),
            "avg": round(sum(values) / len(values), 2),
            "p50": round(self.percentile(name, 50), 2),
            "p95": round(self.percentile(name, 95), 2),
            "p99": round(self.percentile(name, 99), 2),
            "max": round(max(values), 2),
        }

    def prometheus_text(self) -> str:
        lines = []
        for name, value in self.counters.items():
            lines.append(f"# TYPE {name} counter")
            lines.append(f"{name} {value}")
        for name, values in self.histograms.items():
            lines.append(f"# TYPE {name} histogram")
            lines.append(f'{name}_count {len(values)}')
            lines.append(f'{name}_sum {sum(values):.2f}')
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# 成本追踪
# ---------------------------------------------------------------------------


@dataclass
class CostTracker:
    """按 step 记录 token 与成本，用于「每任务成本」评估。"""

    price_in: float = 0.28
    price_out: float = 0.42
    steps: list[dict[str, Any]] = field(default_factory=list)

    def record(self, step: str, input_tokens: int, output_tokens: int) -> dict[str, Any]:
        cost = input_tokens / 1_000_000 * self.price_in + output_tokens / 1_000_000 * self.price_out
        entry = {
            "step": step,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": round(cost, 6),
        }
        self.steps.append(entry)
        return entry

    @property
    def total(self) -> dict[str, Any]:
        return {
            "steps": len(self.steps),
            "input_tokens": sum(s["input_tokens"] for s in self.steps),
            "output_tokens": sum(s["output_tokens"] for s in self.steps),
            "cost_usd": round(sum(s["cost_usd"] for s in self.steps), 6),
        }


__all__ = [
    "ApprovalRequired",
    "check_tool_permission",
    "resolve_role",
    "READ_ONLY_TOOL_NAMES",
    "DANGEROUS_TOOL_NAMES",
    "TransientError",
    "PermanentError",
    "FlakyService",
    "retry_call",
    "CircuitBreaker",
    "FallbackChain",
    "IdempotencyStore",
    "SecretProvider",
    "PIIRedactor",
    "DurableTaskQueue",
    "Metrics",
    "CostTracker",
]
