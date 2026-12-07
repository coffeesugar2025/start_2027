"""探查已安装框架的真实 API，输出到 api_report.txt 供后续 notebook 编写参考。"""

from __future__ import annotations

import inspect
import io
from contextlib import redirect_stdout

out = io.StringIO()


def sig(obj, label):
    try:
        print(f"{label}: {inspect.signature(obj)}")
    except Exception as exc:  # noqa: BLE001
        print(f"{label}: <no signature> {exc}")


with redirect_stdout(out):
    import deepagents
    import langchain
    import langgraph
    from langchain.agents import create_agent

    sig(create_agent, "langchain.agents.create_agent")

    import langchain.agents.middleware as mw

    print("\n[langchain.agents.middleware]")
    print([n for n in dir(mw) if not n.startswith("_")])

    from langchain.agents.middleware import (
        AgentMiddleware,
        HumanInTheLoopMiddleware,
        ModelFallbackMiddleware,
        SummarizationMiddleware,
        ToolCallLimitMiddleware,
    )

    sig(HumanInTheLoopMiddleware, "HumanInTheLoopMiddleware.__init__")
    sig(SummarizationMiddleware, "SummarizationMiddleware.__init__")
    sig(ModelFallbackMiddleware, "ModelFallbackMiddleware.__init__")
    sig(ToolCallLimitMiddleware, "ToolCallLimitMiddleware.__init__")
    print("AgentMiddleware hooks:", [n for n in dir(AgentMiddleware) if n.startswith(("before_", "after_", "wrap_"))])

    from langchain_core.language_models.chat_models import BaseChatModel as BCM

    print("\n[BaseChatModel]")
    print("has profile:", hasattr(BCM, "profile"))
    try:
        print("profile attr:", BCM.profile)
    except Exception as exc:  # noqa: BLE001
        print("profile err:", exc)
    print("model_fields:", list(BCM.model_fields))
    sig(BCM.bind_tools, "BaseChatModel.bind_tools")
    sig(BCM.with_structured_output, "BaseChatModel.with_structured_output")

    from langchain.chat_models import init_chat_model

    sig(init_chat_model, "init_chat_model")

    print("\n[langgraph]")
    from langgraph.graph import END, START, StateGraph

    sig(StateGraph.__init__, "StateGraph.__init__")
    sig(StateGraph.add_node, "StateGraph.add_node")
    sig(StateGraph.add_edge, "StateGraph.add_edge")
    sig(StateGraph.add_conditional_edges, "StateGraph.add_conditional_edges")
    sig(StateGraph.compile, "StateGraph.compile")

    from langgraph.types import Command, interrupt

    sig(Command, "Command")
    sig(interrupt, "interrupt")
    print("START/END:", START, END)

    from langgraph.checkpoint.sqlite import SqliteSaver

    sig(SqliteSaver.from_conn_string, "SqliteSaver.from_conn_string")

    from langgraph.store.memory import InMemoryStore

    sig(InMemoryStore.__init__, "InMemoryStore.__init__")

    print("\n[deepagents]")
    print("dir:", [n for n in dir(deepagents) if not n.startswith("_")])
    from deepagents import create_deep_agent

    sig(create_deep_agent, "create_deep_agent")

    import deepagents.middleware as dmw

    print("middleware:", [n for n in dir(dmw) if not n.startswith("_")])

    from langchain_mcp_adapters.client import MultiServerMCPClient

    sig(MultiServerMCPClient.__init__, "MultiServerMCPClient.__init__")
    print("methods:", [n for n in dir(MultiServerMCPClient) if not n.startswith("_")])

    from langchain_core.tools import tool

    sig(tool, "tool")

    print("\n[tool decorator]")
    from langchain_core.tools import BaseTool

    print("BaseTool fields:", list(BaseTool.model_fields))

    print("\n[sqlite saver]")
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver  # noqa: F401

    print("AsyncSqliteSaver ok")

    print("\nversions:", langchain.__version__, langgraph.__version__ if hasattr(langgraph, "__version__") else "")

print(out.getvalue())
with open("api_report.txt", "w", encoding="utf-8") as fh:
    fh.write(out.getvalue())
