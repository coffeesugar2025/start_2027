"""业务工具层：电商履约 + 企业运维。

这一层是「Agent 与真实世界交互」的边界，也是本书反复强调的三件事的落点：

1. **参数校验**：全部用 Pydantic 模型（``args_schema``）约束；
2. **读写分离**：只读工具可自由调用，写工具必须过权限与审批；
3. **可审计**：任何写操作都写 hash-chain 审计日志，可验证未被篡改。
"""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from agent_learning import data
from agent_learning.enterprise import ApprovalRequired, check_tool_permission, current_actor

# ---------------------------------------------------------------------------
# 参数模型
# ---------------------------------------------------------------------------


class OrderIdArgs(BaseModel):
    order_id: str = Field(description="订单号，例如 SO20240512001")


class InventoryArgs(BaseModel):
    sku: str = Field(description="SKU 编码，例如 SKU-1001")
    warehouse: str | None = Field(default=None, description="仓库编码，可选，例如 WH-SH-01")


class ProductionArgs(BaseModel):
    work_order: str = Field(description="生产工单号，例如 WO-2405-002；也可传 SKU")


class KnowledgeArgs(BaseModel):
    query: str = Field(description="检索问题或关键词")
    top_k: int = Field(default=4, ge=1, le=8, description="返回条数")
    scope: str = Field(default="all", description="检索范围：all / ecom / ops")


class RefundArgs(BaseModel):
    order_id: str = Field(description="订单号")
    amount: float = Field(gt=0, description="退款金额（元）")
    reason: str = Field(default="", description="退款原因")


class ReshipArgs(BaseModel):
    order_id: str = Field(description="订单号")
    qty: int = Field(default=1, ge=1, description="补发数量")
    carrier: str = Field(default="顺丰", description="承运商")


class ScheduleArgs(BaseModel):
    order_id: str = Field(description="订单号")
    new_date: str = Field(description="新的承诺交付日期，格式 YYYY-MM-DD")
    reason: str = Field(default="", description="改期原因")


class NotifyArgs(BaseModel):
    order_id: str = Field(description="订单号")
    channel: str = Field(default="企业微信", description="通知渠道：企业微信/邮件/短信")
    message: str = Field(description="通知内容")


class WriteBackArgs(BaseModel):
    order_id: str = Field(description="订单号")
    note: str = Field(description="要写回的处置说明")
    status: str | None = Field(default=None, description="可选的新状态")


class ServiceArgs(BaseModel):
    service: str = Field(description="服务名，例如 order-service")


class AlertArgs(BaseModel):
    alert_id: str | None = Field(default=None, description="告警 ID，例如 ALERT-9002")
    service: str | None = Field(default=None, description="按服务过滤")


class DiagnosticArgs(BaseModel):
    command: str = Field(description="只读诊断命令，例如 show processlist")
    target: str = Field(default="", description="目标实例或 Pod")


class RestartArgs(BaseModel):
    service: str = Field(description="服务名")
    reason: str = Field(default="", description="重启原因")


class RollbackArgs(BaseModel):
    service: str = Field(description="服务名")
    version: str = Field(description="目标版本，例如 v1.4.2")


class IncidentArgs(BaseModel):
    title: str = Field(description="事件标题")
    severity: str = Field(default="P2", description="P0/P1/P2/P3")
    services: str = Field(default="", description="受影响服务，逗号分隔")


class PageArgs(BaseModel):
    team: str = Field(description="值班团队")
    message: str = Field(description="通知内容")


# ---------------------------------------------------------------------------
# 内部工具函数
# ---------------------------------------------------------------------------

#: 只读诊断命令白名单（生产环境还应叠加用户、租户、资源配额）
ALLOWED_COMMANDS = (
    "show ",
    "select ",
    "info ",
    "kubectl get",
    "kubectl describe",
    "kubectl logs",
    "redis-cli --bigkeys",
    "openssl s_client",
    "df -h",
    "free -m",
)

SIMULATED_OUTPUT = {
    "processlist": (
        "Id  User  Host            db     Command  Time  State   Info\n"
        "31  app   10.2.3.11:5321  order  Query    87    Sending SELECT * FROM orders WHERE ...\n"
        "32  app   10.2.3.12:5322  order  Sleep    612   ''      NULL\n"
        "33  app   10.2.3.13:5323  order  Query    4     ''      INSERT INTO order_lines ..."
    ),
    "threads": "Threads_connected=198  Threads_running=63",
    "bigkeys": "Biggest string: 'inventory:snapshot': 78.4MB\nBiggest hash: 'order:cache': 41.2MB",
    "memory": "used_memory_human=30.7G  maxmemory_human=32.0G  used_memory_pct=0.96",
    "pods": (
        "NAME                                 READY  STATUS             RESTARTS  AGE\n"
        "inventory-service-7d9f-2xk           0/1    CrashLoopBackOff   17        42m\n"
        "inventory-service-7d9f-9ab           1/1    Running            0         6d"
    ),
    "logs": (
        "panic: failed to connect to mysql-order: dial tcp 10.2.0.9:3306: connect: connection refused\n"
        "Last State: Terminated  Reason: OOMKilled  Exit Code: 137"
    ),
    "lag": "topic=order-events backlog=120000 consumer_lag_minutes=18 tps=340",
    "cert": "notAfter=Jun  8 00:00:00 2024 GMT  subject=CN=pay.example.com",
    "default": "OK（模拟只读输出，未在真实环境执行）",
}


def _simulate(command: str, target: str) -> str:
    text = f"{command} {target}".lower()
    for key in ("processlist", "threads", "bigkeys", "memory", "pods", "logs", "lag", "cert"):
        if key in text:
            return SIMULATED_OUTPUT[key]
    if "describe" in text or "get pods" in text:
        return SIMULATED_OUTPUT["pods"]
    if "status" in text:
        return SIMULATED_OUTPUT["threads"]
    return SIMULATED_OUTPUT["default"]


def _require_permission(actor: str | None, tool_name: str, payload: dict[str, Any] | None = None) -> str:
    """统一权限入口：不通过直接抛异常，由上层（Agent/服务）转成审批请求。"""
    actor = actor or current_actor()
    verdict = check_tool_permission(actor, tool_name, payload or {})
    if not verdict["allowed"]:
        raise PermissionError(f"角色 {verdict['role']} 无权调用 {tool_name}：{verdict['reason']}")
    if verdict["needs_approval"]:
        raise ApprovalRequired(
            tool_name=tool_name,
            action=tool_name,
            amount=(payload or {}).get("amount"),
            approver_role=verdict["approver_role"],
            detail=verdict["reason"],
        )
    return actor


# ---------------------------------------------------------------------------
# 电商履约工具
# ---------------------------------------------------------------------------


@tool("query_order", args_schema=OrderIdArgs)
def query_order(order_id: str) -> dict[str, Any]:
    """根据订单号查询 ERP 订单详情：状态、客户等级、金额、承诺交期、异常类型、物流轨迹。"""
    order = data.find_order(order_id)
    if not order:
        return {"error": f"订单 {order_id} 不存在"}
    customer = data.find_customer(order["customer_id"]) or {}
    return {
        "order_id": order["order_id"],
        "status": order["status"],
        "exception_type": order["exception_type"],
        "priority": order["priority"],
        "amount": order["amount"],
        "customer": customer.get("name"),
        "customer_level": customer.get("level"),
        "promised_delivery": order["promised_delivery"],
        "warehouse": order["warehouse"],
        "lines": order["lines"],
        "shipping": order.get("shipping"),
        "tags": order.get("tags", []),
    }


@tool("query_inventory", args_schema=InventoryArgs)
def query_inventory(sku: str, warehouse: str | None = None) -> dict[str, Any]:
    """查询 WMS 库存：可用量、占用量、安全库存、在途量、库位、库存状态。"""
    item = data.find_inventory(sku, warehouse)
    if not item:
        return {"error": f"SKU {sku} 无库存记录"}
    gap = item["available"] + item["in_transit"] - item["safety_stock"]
    return {**item, "net_gap": gap, "shortage": gap < 0}


@tool("query_production", args_schema=ProductionArgs)
def query_production(work_order: str) -> dict[str, Any]:
    """查询 MES 生产工单：产线、状态、良率、预计完工时间、延误原因、报警记录。"""
    wo = data.find_work_order(work_order)
    if not wo:
        return {"error": f"工单 {work_order} 不存在"}
    return wo


@tool("search_knowledge", args_schema=KnowledgeArgs)
def search_knowledge(query: str, top_k: int = 4, scope: str = "all") -> dict[str, Any]:
    """检索企业知识库（SOP、运维手册）：返回文档标题、版本、片段与引用编号。"""
    from agent_learning.rag import default_index

    index = default_index(scope)
    docs = index.search(query, k=top_k)
    return {
        "query": query,
        "results": [
            {
                "doc_id": d.metadata.get("doc_id"),
                "title": d.metadata.get("title"),
                "version": d.metadata.get("version"),
                "snippet": d.page_content[:400],
            }
            for d in docs
        ],
    }


@tool("create_reship", args_schema=ReshipArgs)
def create_reship(
    order_id: str, qty: int = 1, carrier: str = "顺丰", actor: str | None = None
) -> dict[str, Any]:
    """为订单创建补发单（写操作）：生成补发单号并扣减可用库存。"""
    actor = _require_permission(actor, "create_reship", {"order_id": order_id})
    order = data.find_order(order_id)
    if not order:
        return {"error": f"订单 {order_id} 不存在"}
    reship_id = f"RS{order_id[-6:]}"
    data.audit(actor, "create_reship", order_id, before=order["status"], after=reship_id)
    return {"reship_id": reship_id, "order_id": order_id, "qty": qty, "carrier": carrier, "status": "CREATED"}


@tool("update_order_schedule", args_schema=ScheduleArgs)
def update_order_schedule(
    order_id: str, new_date: str, reason: str = "", actor: str | None = None
) -> dict[str, Any]:
    """修改订单承诺交付日期（写操作）：返回变更前后交期。"""
    actor = _require_permission(actor, "update_order_schedule", {"order_id": order_id})
    order = data.find_order(order_id)
    if not order:
        return {"error": f"订单 {order_id} 不存在"}
    before = order["promised_delivery"]
    data.audit(actor, "update_order_schedule", order_id, before=before, after=new_date)
    return {"order_id": order_id, "before": before, "after": new_date, "reason": reason}


@tool("refund_order", args_schema=RefundArgs)
def refund_order(
    order_id: str, amount: float, reason: str = "", actor: str | None = None
) -> dict[str, Any]:
    """发起订单退款（高危写操作）：金额超过 5000 元必须财务经理审批，不能直接执行。"""
    actor = _require_permission(actor, "refund_order", {"order_id": order_id, "amount": amount})
    data.audit(actor, "refund_order", order_id, before=None, after={"amount": amount, "reason": reason})
    return {"order_id": order_id, "refunded": amount, "status": "REFUND_SUBMITTED", "reason": reason}


@tool("notify_customer", args_schema=NotifyArgs)
def notify_customer(
    order_id: str, message: str, channel: str = "企业微信", actor: str | None = None
) -> dict[str, Any]:
    """向客户发送通知（写操作）：支持企业微信、邮件、短信三个渠道。"""
    actor = _require_permission(actor, "notify_customer", {"order_id": order_id})
    data.audit(actor, "notify_customer", order_id, before=None, after={"channel": channel})
    return {"order_id": order_id, "channel": channel, "sent": True, "preview": message[:60]}


@tool("write_back_erp", args_schema=WriteBackArgs)
def write_back_erp(
    order_id: str, note: str, status: str | None = None, actor: str | None = None
) -> dict[str, Any]:
    """把处置结果写回 ERP（写操作）：追加处理备注，可选更新订单状态。"""
    actor = _require_permission(actor, "write_back_erp", {"order_id": order_id})
    order = data.find_order(order_id)
    before = order["status"] if order else None
    data.audit(actor, "write_back_erp", order_id, before=before, after={"status": status, "note": note})
    return {"order_id": order_id, "before_status": before, "after_status": status or before, "written": True}


# ---------------------------------------------------------------------------
# 企业运维工具
# ---------------------------------------------------------------------------


@tool("query_service", args_schema=ServiceArgs)
def query_service(service: str) -> dict[str, Any]:
    """查询服务档案：所属团队、等级、SLO（可用性与 P99 延迟）、依赖、对应手册。"""
    for svc in data.ops()["services"]:
        if svc["name"] == service:
            return svc
    return {"error": f"服务 {service} 不存在"}


@tool("query_alerts", args_schema=AlertArgs)
def query_alerts(alert_id: str | None = None, service: str | None = None) -> dict[str, Any]:
    """查询当前告警：按告警 ID 或服务过滤，返回等级、指标、状态。"""
    alerts = data.ops()["alerts"]
    if alert_id:
        alerts = [a for a in alerts if a["alert_id"] == alert_id]
    if service:
        alerts = [a for a in alerts if a["service"] == service]
    return {"count": len(alerts), "alerts": alerts}


@tool("run_diagnostic", args_schema=DiagnosticArgs)
def run_diagnostic(command: str, target: str = "") -> dict[str, Any]:
    """执行只读诊断命令（沙箱白名单）：仅允许 show/select/info/kubectl get/describe/logs 等。"""
    lowered = command.strip().lower()
    if not any(lowered.startswith(prefix) for prefix in ALLOWED_COMMANDS):
        raise ValueError(
            f"命令被沙箱拒绝：{command!r}。只允许只读命令，白名单：{', '.join(ALLOWED_COMMANDS)}"
        )
    return {
        "command": command,
        "target": target,
        "read_only": True,
        "output": _simulate(command, target),
    }


@tool("restart_service", args_schema=RestartArgs)
def restart_service(service: str, reason: str = "", actor: str | None = None) -> dict[str, Any]:
    """重启生产服务（高危写操作）：P0 服务必须人工审批，禁止 Agent 直接执行。"""
    actor = _require_permission(actor, "restart_service", {"service": service})
    data.audit(actor, "restart_service", service, before="RUNNING", after="RESTARTING")
    return {"service": service, "status": "RESTARTING", "reason": reason}


@tool("rollback_deploy", args_schema=RollbackArgs)
def rollback_deploy(service: str, version: str, actor: str | None = None) -> dict[str, Any]:
    """回滚服务到指定版本（高危写操作）：需要运维主管审批。"""
    actor = _require_permission(actor, "rollback_deploy", {"service": service})
    data.audit(actor, "rollback_deploy", service, before=None, after=version)
    return {"service": service, "rolled_back_to": version, "status": "ROLLED_BACK"}


@tool("create_incident", args_schema=IncidentArgs)
def create_incident(
    title: str, severity: str = "P2", services: str = "", actor: str | None = None
) -> dict[str, Any]:
    """创建故障事件单（写操作）：返回事件 ID，并登记受影响服务。"""
    actor = _require_permission(actor, "create_incident", {"title": title})
    incident_id = f"INC-{abs(hash(title)) % 10000:04d}"
    data.audit(
        actor, "create_incident", incident_id, before=None, after={"title": title, "severity": severity}
    )
    return {
        "incident_id": incident_id,
        "title": title,
        "severity": severity,
        "services": services.split(",") if services else [],
    }


@tool("page_oncall", args_schema=PageArgs)
def page_oncall(team: str, message: str, actor: str | None = None) -> dict[str, Any]:
    """呼叫值班人员（写操作）：发送告警到指定团队。"""
    actor = _require_permission(actor, "page_oncall", {"team": team})
    data.audit(actor, "page_oncall", team, before=None, after={"message": message[:80]})
    return {"team": team, "paged": True, "message": message[:80]}


# ---------------------------------------------------------------------------
# 注册表
# ---------------------------------------------------------------------------

ECOM_TOOLS = [
    query_order,
    query_inventory,
    query_production,
    search_knowledge,
    create_reship,
    update_order_schedule,
    refund_order,
    notify_customer,
    write_back_erp,
]

OPS_TOOLS = [
    query_service,
    query_alerts,
    search_knowledge,
    run_diagnostic,
    restart_service,
    rollback_deploy,
    create_incident,
    page_oncall,
]

ALL_TOOLS = list({t.name: t for t in ECOM_TOOLS + OPS_TOOLS}.values())
TOOL_REGISTRY = {t.name: t for t in ALL_TOOLS}
READ_ONLY_TOOLS = [
    "query_order",
    "query_inventory",
    "query_production",
    "search_knowledge",
    "query_service",
    "query_alerts",
    "run_diagnostic",
]
DANGEROUS_TOOLS = ["refund_order", "restart_service", "rollback_deploy", "write_back_erp"]


def tool_manifest(tools: list[Any] | None = None) -> list[dict[str, Any]]:
    tools = tools or ALL_TOOLS
    return [
        {
            "name": t.name,
            "description": t.description,
            "args": list(((t.args_schema.model_json_schema().get("properties")) or {}).keys()),
            "read_only": t.name in READ_ONLY_TOOLS,
        }
        for t in tools
    ]


def tools_by_names(names: list[str]) -> list[Any]:
    return [TOOL_REGISTRY[n] for n in names if n in TOOL_REGISTRY]


def dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


__all__ = [
    "ECOM_TOOLS",
    "OPS_TOOLS",
    "ALL_TOOLS",
    "TOOL_REGISTRY",
    "READ_ONLY_TOOLS",
    "DANGEROUS_TOOLS",
    "tool_manifest",
    "tools_by_names",
    "dump",
    "query_order",
    "query_inventory",
    "query_production",
    "search_knowledge",
    "create_reship",
    "update_order_schedule",
    "refund_order",
    "notify_customer",
    "write_back_erp",
    "query_service",
    "query_alerts",
    "run_diagnostic",
    "restart_service",
    "rollback_deploy",
    "create_incident",
    "page_oncall",
]
