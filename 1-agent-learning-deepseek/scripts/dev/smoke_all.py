"""地基冒烟：数据 / 工具 / 权限 / 审计 / RAG / 评测 / Runtime / Trace 全链路。"""

from __future__ import annotations

import json

from agent_learning import data
from agent_learning.enterprise import (
    CircuitBreaker,
    IdempotencyStore,
    Metrics,
    PIIRedactor,
    SecretProvider,
    TransientError,
    check_tool_permission,
    retry_call,
)
from agent_learning.evals import run_suite
from agent_learning.rag import default_index, extractive_answer, faithfulness, recall_at_k
from agent_learning.runtime import default_runtime
from agent_learning.tools import query_inventory, query_order, search_knowledge, tool_manifest
from agent_learning.tracing import Tracer

print("== 数据 ==")
print("orders:", len(data.orders()), "kb docs:", len(data.load_documents()))
print("db:", data.ensure_db().name)
print("sql:", data.query("SELECT order_id, status FROM orders ORDER BY order_id LIMIT 2"))

print("\n== 工具 ==")
print(json.dumps(query_order.invoke({"order_id": "SO20240512001"}), ensure_ascii=False)[:160])
print(json.dumps(query_inventory.invoke({"sku": "SKU-1001"}), ensure_ascii=False)[:160])
kn = search_knowledge.invoke({"query": "退款超过 50000 元审批", "top_k": 3})
print("kb hits:", [r["doc_id"] for r in kn["results"]])
print("tools:", len(tool_manifest()))

print("\n== 权限 ==")
for actor, tool, payload in [
    ("U-1001", "query_order", {}),
    ("U-1001", "refund_order", {"amount": 12000}),
    ("U-1001", "refund_order", {"amount": 120}),
    ("agent", "restart_service", {"service": "order-service"}),
    ("U-2001", "restart_service", {"service": "order-service"}),
]:
    print(actor, tool, check_tool_permission(actor, tool, payload))

print("\n== 审计 ==")
data.audit("U-1001", "test_action", "SO20240512001", before="A", after="B")
print("chain ok:", data.verify_audit_chain())

print("\n== RAG ==")
index = default_index()
docs = index.search("退款超过 50000 元需要谁审批", k=3)
print("top docs:", [d.metadata["doc_id"] for d in docs])
print("recall:", recall_at_k([d.metadata["doc_id"] for d in docs], ["SOP-REFUND-QUALITY", "SOP-ORDER-EXCEPTION"], 3))
answer = extractive_answer("退款超过 50000 元需要谁审批", docs)
print("extractive:", answer[:120])
print("faithful:", faithfulness(answer, [d.page_content for d in docs]))

print("\n== 评测 ==")
report = run_suite(
    "smoke",
    [{"case_id": "c1", "input": "查订单", "expected_tools": ["query_order"], "expected_keywords": ["SO20240512001"]}],
    lambda case: {"answer": "订单 SO20240512001 状态 PAID", "tools": ["query_order"], "tokens": 12, "cost_usd": 0.0001},
    save=False,
)
print(report.summary())

print("\n== Runtime ==")
rt = default_runtime(actor="U-1001")
state = rt.run("帮我查一下订单 SO20240512001 的状态和库存")
print(state.summary())
print("events:", [e["type"] for e in state.events])

print("\n== 审批 Runtime ==")
state2 = rt.run("给订单 SO20240512001 退款 12000 元")
print("status:", state2.status, "pending:", (state2.pending or {}).get("tool"))
state3 = rt.approve(state2, approved=False, note="金额过大，先走财务")
print("after reject:", state3.status, str(state3.answer)[:80])

print("\n== Trace ==")
tracer = Tracer("demo")
with tracer.span("root", kind="run"):
    with tracer.span("llm", kind="llm", model="fake"):
        tracer.add_event("tokens", n=10)
    with tracer.span("tool", kind="tool", tool="query_order"):
        pass
print(tracer.render())
print(tracer.summary())

print("\n== 其他 ==")
print("pii:", PIIRedactor().redact("联系人 13812345678 邮箱 a.b@x.com"))
print("secret:", SecretProvider.mask("sk-abcdef123456"))
print("retry:", retry_call(lambda: 42, attempts=2))
cb = CircuitBreaker(failure_threshold=2, recovery_timeout=0.01)
for _ in range(3):
    try:
        cb.call(lambda: (_ for _ in ()).throw(TransientError("boom")))
    except TransientError:
        pass
print("breaker:", cb.snapshot())
print("idem:", IdempotencyStore().run_once("k1", "demo", lambda: {"ok": 1}))
m = Metrics()
for v in (10, 20, 30, 40, 50):
    m.observe("latency_ms", v)
print("metrics:", m.summary("latency_ms"))
