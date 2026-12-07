"""Crash/restart proof for LangGraph PostgreSQL checkpoint recovery.

Run through tests/integration/test_postgres_runtime_reliability.py, or manually:
  TEST_POSTGRES_URL=postgresql://... python scripts/chaos/checkpoint_crash_recovery.py crash <thread-id> <marker>
  TEST_POSTGRES_URL=postgresql://... python scripts/chaos/checkpoint_crash_recovery.py resume <thread-id> <marker>
"""
from __future__ import annotations

import os
import sys
from typing import TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph


class State(TypedDict, total=False):
    step_one: str
    step_two: str


def main() -> int:
    if len(sys.argv) != 4:
        raise SystemExit("usage: checkpoint_crash_recovery.py <crash|resume> <thread-id> <marker>")
    mode, thread_id, marker = sys.argv[1:]
    database_url = os.environ.get("TEST_POSTGRES_URL") or os.environ.get("CHECKPOINT_DATABASE_URL")
    if not database_url:
        raise SystemExit("TEST_POSTGRES_URL or CHECKPOINT_DATABASE_URL is required")
    database_url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)

    def step_one(_: State):
        with open(marker, "a", encoding="utf-8") as handle:
            handle.write("step_one\n")
            handle.flush()
            os.fsync(handle.fileno())
        return {"step_one": "completed"}

    def step_two(_: State):
        if mode == "crash":
            # Deliberately bypass Python cleanup to model SIGKILL / abrupt process death.
            os._exit(91)
        return {"step_two": "completed"}

    graph = StateGraph(State)
    graph.add_node("step_one", step_one)
    graph.add_node("step_two", step_two)
    graph.add_edge(START, "step_one")
    graph.add_edge("step_one", "step_two")
    graph.add_edge("step_two", END)

    with PostgresSaver.from_conn_string(database_url) as saver:
        saver.setup()
        app = graph.compile(checkpointer=saver)
        app.invoke(
            {"step_one": "", "step_two": ""},
            config={"configurable": {"thread_id": thread_id}},
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
