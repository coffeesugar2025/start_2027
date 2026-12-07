"""数据访问层：JSON 知识源 → SQLite 业务库 → 统一查询接口。

Notebook 与综合案例都通过这里拿数据，保证「一份数据、多处复用」。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from langchain_core.documents import Document

from agent_learning.config import ARTIFACTS_DIR, DATA_DIR

DB_PATH = ARTIFACTS_DIR / "erp.db"


# ---------------------------------------------------------------------------
# JSON 读取
# ---------------------------------------------------------------------------


def load_json(relative: str) -> Any:
    path = DATA_DIR / relative
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def load_jsonl(relative: str) -> list[dict[str, Any]]:
    path = DATA_DIR / relative
    rows = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def orders() -> list[dict[str, Any]]:
    return load_json("orders.json")["orders"]


def customers() -> list[dict[str, Any]]:
    return load_json("customers.json")["customers"]


def inventory() -> list[dict[str, Any]]:
    return load_json("inventory.json")["inventory"]


def production() -> dict[str, Any]:
    return load_json("production.json")


def ops() -> dict[str, Any]:
    return load_json("ops/services.json")


def policies() -> dict[str, Any]:
    return load_json("policies.json")


def find_order(order_id: str) -> dict[str, Any] | None:
    for order in orders():
        if order["order_id"].upper() == order_id.strip().upper():
            return order
    return None


def find_customer(customer_id: str) -> dict[str, Any] | None:
    for customer in customers():
        if customer["customer_id"] == customer_id:
            return customer
    return None


def find_inventory(sku: str, warehouse: str | None = None) -> dict[str, Any] | None:
    for item in inventory():
        if item["sku"].upper() == sku.strip().upper() and (
            warehouse is None or item["warehouse"] == warehouse
        ):
            return item
    return None


def find_work_order(work_order: str) -> dict[str, Any] | None:
    key = work_order.strip().upper()
    for wo in production()["work_orders"]:
        if wo["work_order"].upper() == key or wo["sku"].upper() == key:
            return wo
    return None


# ---------------------------------------------------------------------------
# 知识库文档
# ---------------------------------------------------------------------------


def parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    _, front, body = text.split("---", 2)
    return yaml.safe_load(front) or {}, body.lstrip("\n")


def knowledge_files(scope: str = "all") -> list[Path]:
    files: list[Path] = []
    if scope in {"all", "ecom"}:
        files += sorted((DATA_DIR / "kb").glob("*.md"))
    if scope in {"all", "ops"}:
        files += sorted((DATA_DIR / "ops" / "kb").glob("*.md"))
    return files


def load_documents(scope: str = "all") -> list[Document]:
    """加载知识库文档，front matter 变成 metadata（doc_id / version / acl）。"""
    docs: list[Document] = []
    for path in knowledge_files(scope):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        docs.append(
            Document(
                page_content=body,
                metadata={
                    "doc_id": meta.get("doc_id", path.stem),
                    "title": meta.get("title", path.stem),
                    "version": str(meta.get("version", "1.0")),
                    "updated_at": str(meta.get("updated_at", "")),
                    "owner": meta.get("owner", ""),
                    "acl": meta.get("acl", []),
                    "source": str(path.relative_to(DATA_DIR)),
                    "scope": "ops" if "ops" in path.parts else "ecom",
                },
            )
        )
    return docs


def golden(name: str) -> list[dict[str, Any]]:
    return load_jsonl(f"golden/{name}.jsonl")


# ---------------------------------------------------------------------------
# SQLite 业务库
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY, name TEXT, level TEXT, region TEXT, credit_limit REAL
);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY, customer_id TEXT, status TEXT, exception_type TEXT,
    amount REAL, priority TEXT, warehouse TEXT, created_at TEXT, promised_delivery TEXT,
    payload TEXT
);
CREATE TABLE IF NOT EXISTS order_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, sku TEXT, qty INTEGER, unit_price REAL
);
CREATE TABLE IF NOT EXISTS inventory (
    sku TEXT PRIMARY KEY, name TEXT, warehouse TEXT, available INTEGER, allocated INTEGER,
    safety_stock INTEGER, in_transit INTEGER, status TEXT
);
CREATE TABLE IF NOT EXISTS work_orders (
    work_order TEXT PRIMARY KEY, sku TEXT, qty INTEGER, line TEXT, status TEXT, eta TEXT,
    yield_rate REAL, delay_reason TEXT
);
CREATE TABLE IF NOT EXISTS ops_services (
    name TEXT PRIMARY KEY, tier TEXT, owner TEXT, availability_slo REAL, p99_slo INTEGER
);
CREATE TABLE IF NOT EXISTS ops_alerts (
    alert_id TEXT PRIMARY KEY, service TEXT, title TEXT, severity TEXT, status TEXT, fired_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, action TEXT, target TEXT,
    before TEXT, after TEXT, request_id TEXT, prev_hash TEXT, hash TEXT
);
CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY, action TEXT, target TEXT, payload TEXT, requester TEXT,
    approver TEXT, status TEXT, created_at TEXT, decided_at TEXT
);
CREATE TABLE IF NOT EXISTS async_tasks (
    task_id TEXT PRIMARY KEY, kind TEXT, payload TEXT, status TEXT, attempts INTEGER,
    result TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS idempotency (
    key TEXT PRIMARY KEY, action TEXT, result TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS eval_runs (
    run_id TEXT PRIMARY KEY, suite TEXT, score REAL, passed INTEGER, total INTEGER,
    detail TEXT, created_at TEXT
);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path or DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def ensure_db(path: Path | None = None, force: bool = False) -> Path:
    """把 JSON 数据灌进 SQLite，供 Text2SQL / 事务 / 审计章节使用。"""
    target = path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not force:
        return target
    if target.exists():
        target.unlink()
    conn = connect(target)
    with conn:
        for customer in customers():
            conn.execute(
                "INSERT OR REPLACE INTO customers VALUES (?,?,?,?,?)",
                (
                    customer["customer_id"],
                    customer["name"],
                    customer["level"],
                    customer["region"],
                    customer["credit_limit"],
                ),
            )
        for order in orders():
            conn.execute(
                "INSERT OR REPLACE INTO orders VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    order["order_id"],
                    order["customer_id"],
                    order["status"],
                    order["exception_type"],
                    order["amount"],
                    order["priority"],
                    order["warehouse"],
                    order["created_at"],
                    order["promised_delivery"],
                    json.dumps(order, ensure_ascii=False),
                ),
            )
            for line in order["lines"]:
                conn.execute(
                    "INSERT INTO order_lines (order_id, sku, qty, unit_price) VALUES (?,?,?,?)",
                    (order["order_id"], line["sku"], line["qty"], line["unit_price"]),
                )
        for item in inventory():
            conn.execute(
                "INSERT OR REPLACE INTO inventory VALUES (?,?,?,?,?,?,?,?)",
                (
                    item["sku"],
                    item["name"],
                    item["warehouse"],
                    item["available"],
                    item["allocated"],
                    item["safety_stock"],
                    item["in_transit"],
                    item["status"],
                ),
            )
        for wo in production()["work_orders"]:
            conn.execute(
                "INSERT OR REPLACE INTO work_orders VALUES (?,?,?,?,?,?,?,?)",
                (
                    wo["work_order"],
                    wo["sku"],
                    wo["qty"],
                    wo["line"],
                    wo["status"],
                    wo["eta"],
                    wo["yield_rate"],
                    wo.get("delay_reason", ""),
                ),
            )
        for svc in ops()["services"]:
            conn.execute(
                "INSERT OR REPLACE INTO ops_services VALUES (?,?,?,?,?)",
                (
                    svc["name"],
                    svc["tier"],
                    svc["owner"],
                    svc["slo"]["availability"],
                    svc["slo"]["p99_latency_ms"],
                ),
            )
        for alert in ops()["alerts"]:
            conn.execute(
                "INSERT OR REPLACE INTO ops_alerts VALUES (?,?,?,?,?,?)",
                (
                    alert["alert_id"],
                    alert["service"],
                    alert["title"],
                    alert["severity"],
                    alert["status"],
                    alert["fired_at"],
                ),
            )
    conn.close()
    return target


def query(sql: str, params: tuple[Any, ...] = (), path: Path | None = None) -> list[dict[str, Any]]:
    conn = connect(path)
    try:
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 审计哈希链
# ---------------------------------------------------------------------------


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def audit(
    actor: str,
    action: str,
    target: str,
    before: Any = None,
    after: Any = None,
    request_id: str | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """追加一条防篡改审计日志（hash chain）。"""
    conn = connect(path)
    try:
        last = conn.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
        prev_hash = last["hash"] if last else "GENESIS"
        body = {
            "ts": _now(),
            "actor": actor,
            "action": action,
            "target": target,
            "before": before,
            "after": after,
            "request_id": request_id,
            "prev_hash": prev_hash,
        }
        digest = hashlib.sha256(
            json.dumps(body, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()
        with conn:
            conn.execute(
                "INSERT INTO audit_log (ts, actor, action, target, before, after, request_id, prev_hash, hash)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    body["ts"],
                    actor,
                    action,
                    target,
                    json.dumps(before, ensure_ascii=False),
                    json.dumps(after, ensure_ascii=False),
                    request_id,
                    prev_hash,
                    digest,
                ),
            )
        body["hash"] = digest
        return body
    finally:
        conn.close()


def verify_audit_chain(path: Path | None = None) -> tuple[bool, int]:
    conn = connect(path)
    try:
        rows = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    finally:
        conn.close()
    prev = "GENESIS"
    for row in rows:
        body = {
            "ts": row["ts"],
            "actor": row["actor"],
            "action": row["action"],
            "target": row["target"],
            "before": json.loads(row["before"]) if row["before"] else None,
            "after": json.loads(row["after"]) if row["after"] else None,
            "request_id": row["request_id"],
            "prev_hash": row["prev_hash"],
        }
        digest = hashlib.sha256(
            json.dumps(body, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()
        if row["prev_hash"] != prev or digest != row["hash"]:
            return False, len(rows)
        prev = row["hash"]
    return True, len(rows)


__all__ = [
    "DB_PATH",
    "load_json",
    "load_jsonl",
    "orders",
    "customers",
    "inventory",
    "production",
    "ops",
    "policies",
    "find_order",
    "find_customer",
    "find_inventory",
    "find_work_order",
    "load_documents",
    "parse_front_matter",
    "golden",
    "connect",
    "ensure_db",
    "query",
    "audit",
    "verify_audit_chain",
]
