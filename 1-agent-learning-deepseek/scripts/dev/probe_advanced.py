"""探查高级能力：HITL 中断/恢复、deepagents、MCP、SQLite 检查点。"""

from __future__ import annotations

import asyncio
import json

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agent_learning.offline import FakeChatModel
from agent_learning.tools import query_order, refund_order

print("=== 1. HITL + checkpointer ===")
agent = create_agent(
    model=FakeChatModel(),
    tools=[query_order, refund_order],
    middleware=[HumanInTheLoopMiddleware(interrupt_on={"refund_order": True})],
    checkpointer=InMemorySaver(),
)
cfg = {"configurable": {"thread_id": "t-hitl"}}
res = agent.invoke({"messages": [HumanMessage("给订单 SO20240512001 退款 12000 元")]}, config=cfg)
print("keys:", list(res.keys()))
print("interrupt:", res.get("__interrupt__"))
state = agent.get_state(cfg)
print("next:", state.next)
for payload in (
    {"decisions": [{"type": "approve"}]},
    [{"type": "approve"}],
    {"type": "approve"},
):
    try:
        out = agent.invoke(Command(resume=payload), config=cfg)
        print("resume ok with", payload, "->", str(out["messages"][-1].content)[:80])
        break
    except Exception as exc:  # noqa: BLE001
        print("resume failed", type(exc).__name__, str(exc)[:160])

print("\n=== 2. deepagents ===")
try:
    from deepagents import create_deep_agent

    da = create_deep_agent(model=FakeChatModel(), tools=[query_order])
    out = da.invoke({"messages": [HumanMessage("查一下 SO20240512001 的状态，并写个总结文件")]})
    print("ok, messages:", len(out["messages"]))
    for m in out["messages"][:6]:
        print(" ", type(m).__name__, str(m.content)[:100], getattr(m, "tool_calls", ""))
except Exception as exc:  # noqa: BLE001
    print("deepagents failed:", type(exc).__name__, str(exc)[:300])

print("\n=== 3. MCP (fastmcp in-memory + http) ===")
try:
    from fastmcp import Client, FastMCP

    mcp = FastMCP("erp-tools")

    @mcp.tool
    def erp_query_order(order_id: str) -> str:
        """查询订单"""
        return json.dumps({"order_id": order_id, "status": "PAID"}, ensure_ascii=False)

    @mcp.tool
    def erp_stock(sku: str) -> str:
        """查询库存"""
        return json.dumps({"sku": sku, "available": 6}, ensure_ascii=False)

    async def in_memory():
        async with Client(mcp) as client:
            tools = await client.list_tools()
            print("tools:", [t.name for t in tools])
            result = await client.call_tool("erp_query_order", {"order_id": "SO20240512001"})
            print("call:", str(result)[:120])

    asyncio.run(in_memory())
except Exception as exc:  # noqa: BLE001
    print("fastmcp in-memory failed:", type(exc).__name__, str(exc)[:300])

print("\n=== 4. MCP over HTTP + langchain adapter ===")
try:
    import threading
    import time

    import uvicorn
    from langchain_mcp_adapters.client import MultiServerMCPClient

    app = mcp.http_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=8799, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        if server.started:
            break
        time.sleep(0.1)
    print("server started:", server.started)

    async def via_adapter():
        client = MultiServerMCPClient(
            {"erp": {"transport": "streamable_http", "url": "http://127.0.0.1:8799/mcp"}}
        )
        tools = await client.get_tools()
        print("adapter tools:", [t.name for t in tools])
        print("invoke:", tools[0].invoke({"order_id": "SO20240512001"})[:120] if tools else "none")

    asyncio.run(via_adapter())
    server.should_exit = True
except Exception as exc:  # noqa: BLE001
    print("mcp http failed:", type(exc).__name__, str(exc)[:300])

print("\n=== 5. SqliteSaver ===")
try:
    import tempfile
    from pathlib import Path

    from langgraph.checkpoint.sqlite import SqliteSaver

    path = Path(tempfile.gettempdir()) / "probe_cp.db"
    with SqliteSaver.from_conn_string(str(path)) as saver:
        g = create_agent(model=FakeChatModel(), tools=[query_order], checkpointer=saver)
        cfg2 = {"configurable": {"thread_id": "t-sqlite"}}
        g.invoke({"messages": [HumanMessage("查 SO20240512001")]}, config=cfg2)
        hist = list(g.get_state_history(cfg2))
        print("history len:", len(hist), "next:", hist[0].next)
except Exception as exc:  # noqa: BLE001
    print("sqlite saver failed:", type(exc).__name__, str(exc)[:300])
