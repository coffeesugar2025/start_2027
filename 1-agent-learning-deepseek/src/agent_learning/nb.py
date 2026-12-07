"""Notebook 展示小工具：统一输出格式，让 50 个 Notebook 观感一致。"""

from __future__ import annotations

import json
from typing import Any, Iterable, Sequence

BAR = "─" * 72


def banner(title: str, subtitle: str = "") -> None:
    print(BAR)
    print(f"  {title}")
    if subtitle:
        print(f"  {subtitle}")
    print(BAR)


def section(title: str) -> None:
    print(f"\n▌{title}")


def kv(pairs: dict[str, Any]) -> None:
    width = max((len(k) for k in pairs), default=0)
    for key, value in pairs.items():
        print(f"  {key.ljust(width)} : {value}")


def show_messages(messages: Sequence[Any], max_len: int = 220) -> None:
    """按顺序展示一条 Agent 轨迹的消息序列。"""
    print(f"{'#':>2} {'TYPE':<12} {'TOOL_CALLS / CONTENT'}")
    for i, msg in enumerate(messages, start=1):
        kind = type(msg).__name__.replace("Message", "")
        calls = getattr(msg, "tool_calls", None)
        if calls:
            body = " | ".join(f"{c['name']}({json.dumps(c['args'], ensure_ascii=False)})" for c in calls)
        else:
            text = msg.content if isinstance(msg.content, str) else json.dumps(msg.content, ensure_ascii=False)
            body = text.replace("\n", " ")[:max_len]
        print(f"{i:>2} {kind:<12} {body}")


def show_tools(tools: Iterable[Any]) -> None:
    print(f"{'TOOL':<28} {'READ-ONLY':<10} DESCRIPTION")
    for tool in tools:
        name = getattr(tool, "name", str(tool))
        desc = (getattr(tool, "description", "") or "").replace("\n", " ")[:90]
        from agent_learning.enterprise import READ_ONLY_TOOL_NAMES

        print(f"{name:<28} {str(name in READ_ONLY_TOOL_NAMES):<10} {desc}")


def table(rows: list[dict[str, Any]], columns: Sequence[str] | None = None, limit: int = 20) -> None:
    """轻量表格（不依赖 pandas 的显示配置）。"""
    if not rows:
        print("(empty)")
        return
    columns = list(columns or rows[0].keys())
    widths = {
        col: max(len(str(col)), max(len(str(row.get(col, ""))) for row in rows[:limit])) for col in columns
    }
    header = "  ".join(str(col).ljust(widths[col]) for col in columns)
    print(header)
    print("  ".join("-" * widths[col] for col in columns))
    for row in rows[:limit]:
        print("  ".join(str(row.get(col, ""))[: widths[col]].ljust(widths[col]) for col in columns))
    if len(rows) > limit:
        print(f"... 共 {len(rows)} 行，仅显示前 {limit} 行")


def tree(path: Any, max_depth: int = 2) -> None:
    from pathlib import Path

    root = Path(path)

    def walk(node: Path, prefix: str = "", depth: int = 0) -> None:
        if depth > max_depth:
            return
        entries = sorted([p for p in node.iterdir() if not p.name.startswith((".", "__"))])
        for entry in entries:
            marker = "/" if entry.is_dir() else ""
            print(f"{prefix}{entry.name}{marker}")
            if entry.is_dir():
                walk(entry, prefix + "  ", depth + 1)

    print(f"{root.name}/")
    walk(root, "  ")


__all__ = ["banner", "section", "kv", "show_messages", "show_tools", "table", "tree", "BAR"]
