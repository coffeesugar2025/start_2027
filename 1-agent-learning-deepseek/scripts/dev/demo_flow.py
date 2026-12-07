"""无头演示：跑一遍电商订单异常闭环，打印关键事件与最终报告。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastapi.testclient import TestClient

from apps.backend.app.main import app


def collect(client: TestClient, url: str, body: dict, headers: dict) -> list[tuple[str, dict]]:
    events = []
    with client.stream("POST", url, json=body, headers=headers) as response:
        event = None
        for line in response.iter_lines():
            if line.startswith("event:"):
                event = line.split(":", 1)[1].strip()
            elif line.startswith("data:") and event:
                events.append((event, json.loads(line.split(":", 1)[1])))
                event = None
    return events


def main() -> None:
    with TestClient(app) as client:
        user = {"X-User-Id": "U-1001"}
        session = client.post("/api/sessions", json={"scenario": "ecom"}, headers=user).json()
        question = "SO20240512001 库存不够，承诺 5-15 到货，怎么处理？"
        events = collect(
            client,
            "/api/chat",
            {"session_id": session["session_id"], "message": question},
            user,
        )
        print("问题:", question)
        print("事件:", [name for name, _ in events])
        for name, data in events:
            if name == "tool":
                print(f"  tool {data['name']}({data['args']}) ok={data['ok']}")
            if name == "approval":
                print(f"  approval -> {data['tool']} {data['args']} 审批人={data['approver_role']}")
        report = "".join(data.get("delta", "") for name, data in events if name == "message")
        print("\n=== 报告 ===\n" + report)

        done = [data for name, data in events if name == "done"][0]
        trace = client.get(f"/api/trace/{done['run_id']}", headers=user)
        if trace.status_code == 200:
            summary = trace.json()["summary"]
            print(f"\nTrace: {summary['spans']} spans, {summary['duration_ms']} ms")


if __name__ == "__main__":
    main()
