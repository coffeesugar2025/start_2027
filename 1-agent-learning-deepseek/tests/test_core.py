"""共享代码单元测试：数据、权限、RAG、评测、Runtime、离线模型。"""

from __future__ import annotations

import uuid

import pytest

from agent_learning import data
from agent_learning.enterprise import (
    CircuitBreaker,
    IdempotencyStore,
    PIIRedactor,
    TransientError,
    actor_context,
    check_tool_permission,
    current_actor,
)
from agent_learning.evals import RuleJudge, run_suite
from agent_learning.offline import FakeChatModel, HashingEmbeddings
from agent_learning.rag import default_index, faithfulness, recall_at_k
from agent_learning.runtime import default_runtime
from agent_learning.tokens import count_tokens, estimate_cost
from agent_learning.tools import ALL_TOOLS, query_inventory, query_order, refund_order


def test_data_loading():
    assert len(data.orders()) == 6
    docs = data.load_documents()
    assert len(docs) == 11
    assert all(doc.metadata.get("doc_id") for doc in docs)
    assert data.ensure_db().exists()


def test_offline_model_tool_call():
    model = FakeChatModel()
    bound = model.bind_tools([query_order])
    msg = bound.invoke("查一下订单 SO20240512001")
    assert msg.tool_calls and msg.tool_calls[0]["name"] == "query_order"
    assert "SO20240512001" in msg.tool_calls[0]["args"]["order_id"]


def test_permission_matrix():
    assert check_tool_permission("U-1001", "query_order")["allowed"] is True
    assert check_tool_permission("U-1001", "refund_order", {"amount": 12000})["needs_approval"] is True
    assert check_tool_permission("U-1001", "refund_order", {"amount": 120})["needs_approval"] is False
    assert check_tool_permission("U-2001", "restart_service")["needs_approval"] is True
    assert check_tool_permission("agent", "refund_order", {"amount": 1})["needs_approval"] is True


def test_actor_context_and_refund():
    assert current_actor() == "agent"
    with actor_context("U-1001"):
        out = refund_order.invoke({"order_id": "SO20240512001", "amount": 120})
    assert out["status"] == "REFUND_SUBMITTED"
    with actor_context("agent"), pytest.raises(Exception):
        refund_order.invoke({"order_id": "SO20240512001", "amount": 12000})


def test_tool_schema_validation():
    with pytest.raises(Exception):
        query_inventory.invoke({"sku": 123, "warehouse": {"bad": "type"}})
    assert query_inventory.invoke({"sku": "SKU-1001"})["shortage"] is True


def test_rag_retrieval_quality():
    index = default_index()
    docs = index.search("退款超过 50000 元需要谁审批", k=3)
    ids = [d.metadata["doc_id"] for d in docs]
    assert recall_at_k(ids, ["SOP-REFUND-QUALITY", "SOP-ORDER-EXCEPTION"], 3) >= 0.5
    result = faithfulness("退款超过 50000 元需要财务总监审批。", [docs[0].page_content])
    assert 0 <= result["score"] <= 1


def test_evals_harness():
    report = run_suite(
        "unit",
        [{"case_id": "c1", "expected_tools": ["query_order"], "expected_keywords": ["PAID"]}],
        lambda case: {"answer": "订单 PAID", "tools": ["query_order"]},
        save=False,
    )
    assert report.pass_rate == 1.0
    judge = RuleJudge()
    result = report.results[0]
    passed, score, failures = judge.score({"expected_tools": ["x"]}, result)
    assert not passed and failures


def test_runtime_approval_flow():
    rt = default_runtime(actor="U-1001")
    state = rt.run("给订单 SO20240512001 退款 12000 元")
    assert state.status == "WAITING_APPROVAL"
    assert state.pending and state.pending["tool"] == "refund_order"
    done = rt.approve(state, approved=False, note="金额需财务复核")
    assert done.status == "DONE"
    assert any(e["type"] == "approval_decided" for e in done.events)


def test_circuit_breaker_and_idempotency():
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=0.01)
    for _ in range(2):
        with pytest.raises(TransientError):
            breaker.call(lambda: (_ for _ in ()).throw(TransientError("boom")))
    assert breaker.state == "open"
    with pytest.raises(TransientError):
        breaker.call(lambda: 1)

    store = IdempotencyStore()
    key = f"unit-test-{uuid.uuid4().hex[:8]}"
    first = store.run_once(key, "demo", lambda: {"n": 1})
    second = store.run_once(key, "demo", lambda: {"n": 2})
    assert first["cached"] is False and second["cached"] is True


def test_pii_and_tokens():
    text = PIIRedactor().redact("电话 13812345678，邮箱 a.b@example.com")
    assert "13812345678" not in text
    assert count_tokens("你好，世界") >= 3
    assert estimate_cost(1000, 500, 0.28, 0.42) > 0


def test_tool_registry():
    names = {tool.name for tool in ALL_TOOLS}
    assert "query_order" in names and "restart_service" in names
    assert len(names) == 16
    assert HashingEmbeddings().embed_query("测试").__len__() == 384
