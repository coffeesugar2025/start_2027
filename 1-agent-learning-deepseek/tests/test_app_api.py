"""后端 API 冒烟测试（离线模式，不需要 API Key）。"""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from apps.backend.app.main import app

CUSTOMER = {"X-User-Id": "U-1001"}
OPS = {"X-User-Id": "U-2001"}
ADMIN = {"X-User-Id": "U-2002"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def collect_sse(client: TestClient, method: str, url: str, **kwargs: Any) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    with client.stream(method, url, **kwargs) as response:
        assert response.status_code == 200, response.read()
        event = None
        for line in response.iter_lines():
            if not line:
                continue
            if line.startswith("event:"):
                event = line.split(":", 1)[1].strip()
            elif line.startswith("data:") and event:
                events.append((event, json.loads(line.split(":", 1)[1].strip())))
                event = None
    return events


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "langchain" in body["versions"]


def test_me_rbac(client):
    r = client.get("/api/me", headers=CUSTOMER)
    assert r.json()["role"] == "customer_service"
    assert "chat:ecom" in r.json()["permissions"]
    r = client.get("/api/me", headers={"X-User-Id": "U-9999"})
    assert r.status_code == 401


def test_session_and_chat(client):
    session = client.post("/api/sessions", json={"scenario": "ecom"}, headers=CUSTOMER).json()
    sid = session["session_id"]
    events = collect_sse(
        client,
        "POST",
        "/api/chat",
        json={"session_id": sid, "message": "帮我查一下订单 SO20240512001 为什么还没发货"},
        headers=CUSTOMER,
    )
    names = [e[0] for e in events]
    assert "meta" in names and "done" in names
    assert any(e[0] == "tool" and e[1]["name"] == "query_order" for e in events)
    text = "".join(e[1].get("delta", "") for e in events if e[0] == "message")
    assert "SO20240512001" in text
    detail = client.get(f"/api/sessions/{sid}", headers=CUSTOMER).json()
    assert len(detail["messages"]) >= 2


def test_refund_requires_approval(client):
    session = client.post("/api/sessions", json={"scenario": "ecom"}, headers=CUSTOMER).json()
    sid = session["session_id"]
    events = collect_sse(
        client,
        "POST",
        "/api/chat",
        json={"session_id": sid, "message": "给订单 SO20240512001 退款 12000 元"},
        headers=CUSTOMER,
    )
    approvals = [e for e in events if e[0] == "approval"]
    assert approvals, "应当触发人工审批"
    approval = approvals[0][1]
    assert approval["tool"] == "refund_order"
    assert approval["approver_role"] == "finance_manager"
    assert approval["can_approve"] is False  # 客服不能自己批自己的退款

    denied = client.post(
        f"/api/approvals/{approval['approval_id']}",
        json={"decision": "approve"},
        headers=CUSTOMER,
    )
    assert denied.status_code == 403

    resumed = collect_sse(
        client,
        "POST",
        f"/api/approvals/{approval['approval_id']}",
        json={"decision": "approve", "note": "同意退款"},
        headers={"X-User-Id": "U-3001"},
    )
    text = "".join(e[1].get("delta", "") for e in resumed if e[0] == "message")
    assert "refund" in text.lower() or "退款" in text


def test_rbac_blocks_wrong_scenario(client):
    session = client.post("/api/sessions", json={"scenario": "ecom"}, headers=CUSTOMER).json()
    r = client.post(
        "/api/chat",
        json={"session_id": session["session_id"], "message": "查订单"},
        headers=OPS,
    )
    assert r.status_code == 403


def test_kb_search_and_stats(client):
    r = client.get("/api/kb/search", params={"q": "退款审批"}, headers=CUSTOMER)
    assert r.status_code == 200
    assert r.json()["results"]
    stats = client.get("/api/kb/stats", headers=CUSTOMER).json()
    assert stats["docs"] == 11 and stats["chunks"] > 20


def test_eval_run(client):
    r = client.post("/api/eval/run", json={"suite": "ecom_tasks"}, headers=ADMIN)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 8
    assert 0 <= body["pass_rate"] <= 1


def test_ops_alerts(client):
    r = client.get("/api/ops/alerts", headers=OPS)
    assert r.status_code == 200
    assert r.json()["count"] >= 5


def test_tasks(client):
    r = client.post("/api/tasks", json={"kind": "kb_reindex", "payload": {}}, headers=ADMIN)
    assert r.status_code == 200
    tasks = client.get("/api/tasks", headers=ADMIN).json()
    assert "stats" in tasks


def test_ops_chat_and_approval(client):
    session = client.post("/api/sessions", json={"scenario": "ops"}, headers=OPS).json()
    events = collect_sse(
        client,
        "POST",
        "/api/chat",
        json={"session_id": session["session_id"], "message": "ALERT-9002 是什么告警，怎么处理"},
        headers=OPS,
    )
    assert "done" in [e[0] for e in events]
    assert any(e[0] == "tool" and e[1]["name"] == "query_alerts" for e in events)
    text = "".join(e[1].get("delta", "") for e in events if e[0] == "message")
    assert text

    session2 = client.post("/api/sessions", json={"scenario": "ops"}, headers=OPS).json()
    events2 = collect_sse(
        client,
        "POST",
        "/api/chat",
        json={"session_id": session2["session_id"], "message": "重启 order-service"},
        headers=OPS,
    )
    approvals = [e for e in events2 if e[0] == "approval"]
    assert approvals and approvals[0][1]["tool"] == "restart_service"
    assert approvals[0][1]["can_approve"] is False

    resumed = collect_sse(
        client,
        "POST",
        f"/api/approvals/{approvals[0][1]['approval_id']}",
        json={"decision": "approve", "note": "确认影响面后执行"},
        headers=ADMIN,
    )
    assert "done" in [e[0] for e in resumed]
    text2 = "".join(e[1].get("delta", "") for e in resumed if e[0] == "message")
    assert "RESTARTING" in text2 or "重启" in text2

    run_id = [e[1]["run_id"] for e in resumed if e[0] == "done"][0]
    trace = client.get(f"/api/trace/{run_id}", headers=ADMIN)
    assert trace.status_code == 200
    assert trace.json()["summary"]["spans"] >= 1


def test_customer_cannot_use_ops(client):
    session = client.post("/api/sessions", json={"scenario": "ops"}, headers=OPS).json()
    r = client.post(
        "/api/chat",
        json={"session_id": session["session_id"], "message": "查告警"},
        headers=CUSTOMER,
    )
    assert r.status_code == 403
