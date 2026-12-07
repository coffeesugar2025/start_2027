"""两个场景的 Agent 编排。

* 电商履约：LangGraph 状态机（顺序取证 → 分析 → 方案 → 审批中断 → 执行 → 报告）
* 企业运维：DeepAgents（todo 规划 + 子 Agent + 文件系统 + 危险工具审批）
"""

from __future__ import annotations

import operator
import re
import sqlite3
import time
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt

from agent_learning import data
from agent_learning.config import ARTIFACTS_DIR
from agent_learning.enterprise import actor_context, check_tool_permission
from agent_learning.models import get_model
from agent_learning.tools import (
    OPS_TOOLS,
    create_reship,
    query_inventory,
    query_order,
    query_production,
    refund_order,
    search_knowledge,
    update_order_schedule,
    write_back_erp,
)

CP_DB = ARTIFACTS_DIR / "checkpoints.db"


def _checkpointer() -> SqliteSaver:
    CP_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(CP_DB), check_same_thread=False, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    return SqliteSaver(conn)


CHECKPOINTER = _checkpointer()


def _step(tool: str, args: dict[str, Any], result: Any, ms: float, ok: bool = True) -> dict[str, Any]:
    return {
        "tool": tool,
        "args": args,
        "result": result,
        "ms": round(ms, 2),
        "ok": ok,
        "at": time.time(),
    }


def _call(tool: Any, args: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    start = time.perf_counter()
    try:
        result = tool.invoke(args)
        ok = True
    except Exception as exc:  # noqa: BLE001
        result = {"error": f"{type(exc).__name__}: {exc}"}
        ok = False
    return result, _step(tool.name, args, result, (time.perf_counter() - start) * 1000, ok)


# ---------------------------------------------------------------------------
# 电商：状态定义
# ---------------------------------------------------------------------------


class EcomState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    actor: str
    order_id: str
    order: dict[str, Any]
    inventory: dict[str, Any]
    production: dict[str, Any]
    sop: list[dict[str, Any]]
    analysis: dict[str, Any]
    proposal: list[dict[str, Any]]
    decision: dict[str, Any] | None
    execution: dict[str, Any] | None
    report: str
    steps: Annotated[list[dict[str, Any]], operator.add]


def _last_user_text(state: EcomState) -> str:
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


def node_intake(state: EcomState) -> dict[str, Any]:
    text = _last_user_text(state)
    match = re.search(r"SO\d{6,}", text.upper())
    order_id = match.group(0) if match else "SO20240512001"
    return {"order_id": order_id}


def node_order(state: EcomState) -> dict[str, Any]:
    result, step = _call(query_order, {"order_id": state["order_id"]})
    return {"order": result, "steps": [step]}


def node_inventory(state: EcomState) -> dict[str, Any]:
    order = state.get("order") or {}
    lines = order.get("lines") or [{"sku": "SKU-1001"}]
    results = []
    steps = []
    for line in lines:
        result, step = _call(query_inventory, {"sku": line["sku"]})
        results.append(result)
        steps.append(step)
    return {"inventory": results[0] if results else {}, "steps": steps}


def node_production(state: EcomState) -> dict[str, Any]:
    order = state.get("order") or {}
    lines = order.get("lines") or [{"sku": "SKU-1001"}]
    result, step = _call(query_production, {"work_order": lines[0]["sku"]})
    return {"production": result, "steps": [step]}


def node_sop(state: EcomState) -> dict[str, Any]:
    order = state.get("order") or {}
    query = f"{order.get('exception_type', '订单异常')} 处理规范 审批"
    result, step = _call(search_knowledge, {"query": query, "top_k": 3})
    return {"sop": result.get("results", []), "steps": [step]}


def node_analyze(state: EcomState) -> dict[str, Any]:
    order = state.get("order") or {}
    inventory = state.get("inventory") or {}
    production = state.get("production") or {}
    exception = order.get("exception_type", "未知")
    facts = [
        f"订单 {order.get('order_id')} 状态 {order.get('status')}，异常类型：{exception}",
        f"客户等级 {order.get('customer_level')}，承诺交期 {order.get('promised_delivery')}，金额 {order.get('amount')}",
    ]
    if inventory:
        facts.append(
            f"库存 {inventory.get('sku')}：可用 {inventory.get('available')}，占用 {inventory.get('allocated')}，"
            f"安全库存 {inventory.get('safety_stock')}，净缺口 {inventory.get('net_gap')}"
        )
    if production:
        facts.append(
            f"生产工单 {production.get('work_order')} 状态 {production.get('status')}，"
            f"预计完工 {production.get('eta')}，延误原因 {production.get('delay_reason', '无')}"
        )
    if "库存" in exception or (inventory.get("shortage") is True):
        root_cause = "供给不足：可用库存低于订单需求 + 安全库存，且无在途补充"
        impact = "承诺达可能超时，触发 SLA 赔付"
    elif "生产" in exception:
        root_cause = "生产延期：关键物料缺料导致工单顺延"
        impact = "交期风险高，需改期或分批交付"
    elif "物流" in exception:
        root_cause = "承运商滞留：轨迹超过 48 小时未更新"
        impact = "客户体验受损，存在丢件风险"
    elif "质量" in exception or "退货" in exception:
        root_cause = "批次质量异常：不良率超过阈值，同批次需冻结"
        impact = "需退款/换货，并向供应商索赔"
    else:
        root_cause = "需人工进一步核实"
        impact = "暂未识别到履约风险"
    return {
        "analysis": {
            "root_cause": root_cause,
            "impact": impact,
            "facts": facts,
            "severity": order.get("priority", "P2"),
            "citations": [d.get("doc_id") for d in state.get("sop", [])],
        }
    }


ACTION_HINTS = ("处理", "怎么办", "怎么处理", "方案", "退款", "补发", "改期", "执行", "安排", "解决", "建议", "赔付")


def _pick_action(state: EcomState) -> dict[str, Any] | None:
    order = state.get("order") or {}
    text = _last_user_text(state)
    if not any(word in text for word in ACTION_HINTS):
        return None
    amount_match = re.search(r"退款\s*(\d+)", text)
    if "退款" in text:
        amount = float(amount_match.group(1)) if amount_match else float(order.get("amount", 0) or 0)
        return {"tool": "refund_order", "args": {"order_id": state["order_id"], "amount": amount, "reason": "客户申请退款"}}
    if "补发" in text:
        return {"tool": "create_reship", "args": {"order_id": state["order_id"], "qty": 1, "carrier": "顺丰"}}
    exception = order.get("exception_type", "")
    if "质量" in exception or "退货" in exception:
        claim = (order.get("after_sales") or {}).get("claim_amount", 0)
        return {
            "tool": "refund_order",
            "args": {"order_id": state["order_id"], "amount": float(claim), "reason": "质量问题部分退款"},
        }
    if "物流" in exception:
        return {"tool": "create_reship", "args": {"order_id": state["order_id"], "qty": 1, "carrier": "京东物流"}}
    if "生产" in exception:
        return {
            "tool": "update_order_schedule",
            "args": {"order_id": state["order_id"], "new_date": "2024-05-20", "reason": "生产延期，改期"},
        }
    return {
        "tool": "update_order_schedule",
        "args": {"order_id": state["order_id"], "new_date": "2024-05-18", "reason": "库存不足，分批交付"},
    }


def node_propose(state: EcomState) -> dict[str, Any]:
    action = _pick_action(state)
    analysis = state.get("analysis") or {}
    if action is None:
        return {
            "proposal": [
                {
                    "id": "A",
                    "title": "仅输出分析与建议（不执行写操作）",
                    "detail": "用户只是询问原因；如需处置，请明确说明「怎么处理 / 退款 / 补发 / 改期」",
                    "action": None,
                    "risk": "低",
                }
            ]
        }
    proposal = [
        {
            "id": "A",
            "title": f"执行 {action['tool']}",
            "detail": f"{action['args']}",
            "action": action,
            "risk": "中" if action["tool"] != "refund_order" else "高",
        },
        {
            "id": "B",
            "title": "分批交付 + 客户通知",
            "detail": "先发可用部分，剩余按新交期补发，并通知客户",
            "action": {"tool": "update_order_schedule", "args": {"order_id": state["order_id"], "new_date": "2024-05-20", "reason": "分批交付"}},
            "risk": "低",
        },
        {
            "id": "C",
            "title": "升级人工处理",
            "detail": f"{analysis.get('severity')} 级异常，转人工复核",
            "action": None,
            "risk": "低",
        },
    ]
    return {"proposal": proposal}


def node_approval(state: EcomState) -> dict[str, Any]:
    action = (state.get("proposal") or [])[0]["action"]
    verdict = check_tool_permission(state.get("actor", "agent"), action["tool"], action["args"])
    payload = {
        "action_requests": [
            {
                "name": action["tool"],
                "args": action["args"],
                "description": f"{verdict['reason']}",
            }
        ],
        "review_configs": [
            {"action_name": action["tool"], "allowed_decisions": ["approve", "reject", "edit"]}
        ],
        "proposal": state.get("proposal"),
        "analysis": state.get("analysis"),
    }
    decision = interrupt(payload)
    if isinstance(decision, dict) and "decision" in decision:
        return {"decision": decision["decision"]}
    return {"decision": {"type": "approve", "note": "auto"}}


def node_execute(state: EcomState) -> dict[str, Any]:
    decision = state.get("decision") or {"type": "approve"}
    action = (state.get("proposal") or [{}])[0].get("action")
    if not action or decision.get("type") == "reject":
        return {
            "execution": {"status": "REJECTED", "note": decision.get("note", ""), "tool": (action or {}).get("tool")},
            "steps": [_step("approval", {"decision": decision.get("type")}, "rejected", 0.0, False)],
        }
    args = dict(action["args"])
    if decision.get("type") == "edit" and decision.get("args"):
        args.update(decision["args"])
    tool_map = {
        "refund_order": refund_order,
        "create_reship": create_reship,
        "update_order_schedule": update_order_schedule,
        "write_back_erp": write_back_erp,
    }
    tool = tool_map.get(action["tool"])
    if tool is None:
        return {"execution": {"status": "UNSUPPORTED", "tool": action["tool"]}, "steps": []}
    with actor_context(state.get("actor", "agent")):
        result, step = _call(tool, args)
    ok = not (isinstance(result, dict) and result.get("error"))
    return {
        "execution": {"status": "EXECUTED" if ok else "FAILED", "tool": action["tool"], "args": args, "result": result},
        "steps": [step],
    }


def node_report(state: EcomState) -> dict[str, Any]:
    order = state.get("order") or {}
    analysis = state.get("analysis") or {}
    proposal = state.get("proposal") or []
    execution = state.get("execution")
    sop = state.get("sop") or []
    lines = [
        f"## 订单 {order.get('order_id')} 异常分析",
        f"- 状态：{order.get('status')}（{order.get('exception_type')}）",
        f"- 客户：{order.get('customer')}（{order.get('customer_level')} 级）",
        f"- 根因：{analysis.get('root_cause')}",
        f"- 影响：{analysis.get('impact')}",
        "",
        "### 关键事实",
        *[f"- {fact}" for fact in analysis.get("facts", [])],
        "",
        "### 处理方案",
        *[f"- {item['id']}. {item['title']}（风险 {item['risk']}）" for item in proposal],
    ]
    if execution:
        if execution.get("status") == "EXECUTED":
            lines += ["", "### 已执行", f"- 工具：{execution['tool']}", f"- 结果：{execution.get('result')}"]
        elif execution.get("status") == "REJECTED":
            lines += ["", "### 审批结果", f"- 已拒绝：{execution.get('note') or '未说明'}"]
        else:
            lines += ["", f"### 执行状态：{execution.get('status')}"]
    if sop:
        lines += ["", "### 依据（SOP）", *[f"- [{d['doc_id']}] {d['title']} v{d['version']}" for d in sop]]
    chain_ok, chain_len = data.verify_audit_chain()
    lines += ["", f"> 审计链完整：{chain_ok}（{chain_len} 条记录）"]
    report = "\n".join(lines)
    return {"report": report, "messages": [AIMessage(content=report)]}


def _needs_approval(state: EcomState) -> str:
    proposal = state.get("proposal") or []
    action = proposal[0].get("action") if proposal else None
    if not action:
        return "report"
    verdict = check_tool_permission(state.get("actor", "agent"), action["tool"], action["args"])
    if not verdict["allowed"]:
        return "report"
    return "approval" if verdict["needs_approval"] else "execute"


def build_ecom_graph():
    graph = StateGraph(EcomState)
    graph.add_node("intake", node_intake)
    graph.add_node("order", node_order)
    graph.add_node("inventory", node_inventory)
    graph.add_node("production", node_production)
    graph.add_node("sop", node_sop)
    graph.add_node("analyze", node_analyze)
    graph.add_node("propose", node_propose)
    graph.add_node("approval", node_approval)
    graph.add_node("execute", node_execute)
    graph.add_node("report", node_report)

    graph.add_edge(START, "intake")
    graph.add_edge("intake", "order")
    graph.add_edge("order", "inventory")
    graph.add_edge("inventory", "production")
    graph.add_edge("production", "sop")
    graph.add_edge("sop", "analyze")
    graph.add_edge("analyze", "propose")
    graph.add_conditional_edges("propose", _needs_approval, {"approval": "approval", "execute": "execute", "report": "report"})
    graph.add_edge("approval", "execute")
    graph.add_edge("execute", "report")
    graph.add_edge("report", END)
    return graph.compile(checkpointer=CHECKPOINTER, name="ecom_order_exception")


OPS_PROMPT = """你是企业运维值班 Agent。工作方式：
1. 先查告警与服务档案，确认影响面；
2. 检索运维手册（runbook），严格按手册的只读诊断步骤排查；
3. 给出根因假设与处置方案，标注风险；
4. 任何重启、回滚、写操作都必须申请人工审批，禁止直接执行；
5. 结论要引用手册编号。"""

OPS_SUBAGENTS = [
    {
        "name": "triage",
        "description": "告警分诊：判断等级、影响面、是否升级",
        "prompt": "你是告警分诊专家，只做只读查询，输出分级与影响面。",
    },
    {
        "name": "runbook-reader",
        "description": "检索并总结运维手册中的诊断与处置步骤",
        "prompt": "你负责检索 runbook，提炼可执行的诊断命令与处置步骤，必须引用编号。",
    },
]


def build_ops_graph():
    from deepagents import create_deep_agent

    return create_deep_agent(
        model=get_model(),
        tools=OPS_TOOLS,
        system_prompt=OPS_PROMPT,
        subagents=OPS_SUBAGENTS,
        interrupt_on={"restart_service": True, "rollback_deploy": True},
        checkpointer=CHECKPOINTER,
        name="ops_agent",
    )


GRAPHS: dict[str, Any] = {}


def get_graph(scenario: str):
    if scenario not in GRAPHS:
        GRAPHS[scenario] = build_ecom_graph() if scenario == "ecom" else build_ops_graph()
    return GRAPHS[scenario]


def graph_mermaid(scenario: str) -> str:
    return get_graph(scenario).get_graph().draw_mermaid()
