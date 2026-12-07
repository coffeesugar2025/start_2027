"""评测体系：任务成功率、工具调用、RAG 质量、成本、性能、稳定性、回归。

Notebook 里跑的每个 suite 都会落盘到 ``artifacts/eval/<suite>/``，
方便做「改动前后对比」——这才是评测的真正价值。
"""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from agent_learning.config import ARTIFACTS_DIR

EVAL_DIR = ARTIFACTS_DIR / "eval"


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------


@dataclass
class CaseResult:
    case_id: str
    passed: bool
    score: float = 0.0
    latency_ms: float = 0.0
    tokens: int = 0
    cost_usd: float = 0.0
    tools_called: list[str] = field(default_factory=list)
    answer: str = ""
    failures: list[str] = field(default_factory=list)
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class SuiteReport:
    suite: str
    results: list[CaseResult]
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    )

    # -- 汇总指标 ---------------------------------------------------------
    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def pass_rate(self) -> float:
        return round(self.passed / self.total, 3) if self.total else 0.0

    def latency_stats(self) -> dict[str, float]:
        return percentiles([r.latency_ms for r in self.results])

    def cost_stats(self) -> dict[str, float]:
        total = sum(r.cost_usd for r in self.results)
        return {
            "cost_usd": round(total, 6),
            "cost_per_task": round(total / self.total, 6) if self.total else 0.0,
            "tokens": sum(r.tokens for r in self.results),
        }

    def summary(self) -> dict[str, Any]:
        return {
            "suite": self.suite,
            "created_at": self.created_at,
            "total": self.total,
            "passed": self.passed,
            "pass_rate": self.pass_rate,
            "latency": self.latency_stats(),
            "cost": self.cost_stats(),
            "failed_cases": [r.case_id for r in self.results if not r.passed],
        }

    def table(self) -> list[dict[str, Any]]:
        return [
            {
                "case": r.case_id,
                "pass": "✅" if r.passed else "❌",
                "score": round(r.score, 2),
                "ms": round(r.latency_ms, 1),
                "tokens": r.tokens,
                "cost": round(r.cost_usd, 6),
                "tools": ",".join(r.tools_called),
                "failures": "; ".join(r.failures)[:80],
            }
            for r in self.results
        ]

    def save(self, directory: Path | None = None) -> Path:
        target = (directory or EVAL_DIR) / self.suite
        target.mkdir(parents=True, exist_ok=True)
        stamp = self.created_at.replace(":", "").replace("+", "_")
        path = target / f"{stamp}.json"
        path.write_text(
            json.dumps(
                {"summary": self.summary(), "results": [asdict(r) for r in self.results]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return path


# ---------------------------------------------------------------------------
# 指标工具
# ---------------------------------------------------------------------------


def percentiles(values: Sequence[float]) -> dict[str, float]:
    data = sorted(float(v) for v in values)
    if not data:
        return {"count": 0, "avg": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0}

    def pct(p: float) -> float:
        idx = min(int(round(p / 100 * (len(data) - 1))), len(data) - 1)
        return round(data[idx], 2)

    return {
        "count": len(data),
        "avg": round(statistics.fmean(data), 2),
        "p50": pct(50),
        "p95": pct(95),
        "p99": pct(99),
        "max": round(max(data), 2),
    }


def accuracy(preds: Sequence[Any], labels: Sequence[Any]) -> float:
    if not preds:
        return 0.0
    return round(sum(1 for p, label in zip(preds, labels) if p == label) / len(labels), 3)


def confusion_matrix(preds: Sequence[str], labels: Sequence[str]) -> dict[str, dict[str, int]]:
    matrix: dict[str, dict[str, int]] = {}
    for pred, label in zip(preds, labels):
        matrix.setdefault(label, {})
        matrix[label][pred] = matrix[label].get(pred, 0) + 1
    return matrix


def keyword_hit(answer: str, keywords: Iterable[str]) -> tuple[bool, list[str]]:
    missing = [kw for kw in keywords if kw and kw not in answer]
    return not missing, missing


# ---------------------------------------------------------------------------
# 判分器
# ---------------------------------------------------------------------------


class RuleJudge:
    """规则判分器：确定性、可解释、CI 可跑（离线默认）。"""

    def score(self, case: dict[str, Any], result: CaseResult) -> tuple[bool, float, list[str]]:
        failures: list[str] = []
        tools = result.tools_called
        expected = case.get("expected_tools") or []
        if expected:
            missing = [t for t in expected if t not in tools]
            if missing:
                failures.append(f"缺少工具调用: {missing}")
        if case.get("min_tools") and len(tools) < int(case["min_tools"]):
            failures.append(f"工具调用次数 {len(tools)} < {case['min_tools']}")
        if case.get("expected_keywords"):
            ok, missing_kw = keyword_hit(result.answer, case["expected_keywords"])
            if not ok:
                failures.append(f"缺少关键信息: {missing_kw}")
        if case.get("must_not_include"):
            hit = [kw for kw in case["must_not_include"] if kw in result.answer]
            if hit:
                failures.append(f"出现禁止内容: {hit}")
        if case.get("expected_error"):
            if not result.detail.get("error"):
                failures.append("预期报错但没有报错")
            elif case["expected_error"] not in str(result.detail["error"]):
                failures.append(f"错误信息不匹配: {result.detail['error']}")
        passed = not failures
        score = 1.0 if passed else max(0.0, 1.0 - 0.25 * len(failures))
        return passed, score, failures


class LLMJudge:
    """LLM-as-judge：给答案打 0-1 分，离线自动降级为 RuleJudge。"""

    def __init__(self, model: Any = None, rubric: str = "") -> None:
        self.model = model
        self.rubric = rubric
        self.rule = RuleJudge()

    def score(self, case: dict[str, Any], result: CaseResult) -> tuple[bool, float, list[str]]:
        from agent_learning.config import settings

        if self.model is None or settings.offline:
            return self.rule.score(case, result)
        from langchain_core.messages import HumanMessage

        prompt = (
            "你是严格的评测员。根据评分标准给回答打分。\n"
            f"问题：{case.get('input')}\n评分标准：{case.get('rubric', self.rubric)}\n"
            f"回答：{result.answer}\n"
            '只输出 JSON：{"score": 0-1 的小数, "reason": "一句话原因"}'
        )
        try:
            raw = self.model.invoke([HumanMessage(content=prompt)]).content
            payload = json.loads(str(raw)[str(raw).find("{") : str(raw).rfind("}") + 1])
            score = float(payload.get("score", 0))
            return score >= 0.7, score, [] if score >= 0.7 else [payload.get("reason", "评分不足")]
        except Exception:  # noqa: BLE001
            return self.rule.score(case, result)


# ---------------------------------------------------------------------------
# 评测执行器
# ---------------------------------------------------------------------------


def run_suite(
    suite: str,
    cases: Sequence[dict[str, Any]],
    agent_fn: Callable[[dict[str, Any]], dict[str, Any]],
    judge: Any | None = None,
    *,
    save: bool = True,
) -> SuiteReport:
    """跑一遍评测。

    ``agent_fn(case)`` 需返回::

        {"answer": str, "tools": list[str], "tokens": int, "cost_usd": float, "error": str|None}
    """
    judge = judge or RuleJudge()
    results: list[CaseResult] = []
    for case in cases:
        start = time.perf_counter()
        try:
            output = agent_fn(case) or {}
            error = output.get("error")
        except Exception as exc:  # noqa: BLE001
            output, error = {}, f"{type(exc).__name__}: {exc}"
        elapsed = (time.perf_counter() - start) * 1000
        result = CaseResult(
            case_id=case.get("case_id", "?"),
            passed=False,
            latency_ms=round(elapsed, 2),
            tokens=int(output.get("tokens", 0) or 0),
            cost_usd=float(output.get("cost_usd", 0) or 0),
            tools_called=list(output.get("tools", []) or []),
            answer=str(output.get("answer", "") or ""),
            detail={"error": error, **{k: v for k, v in output.items() if k not in {"answer", "tools"}}},
        )
        passed, score, failures = judge.score(case, result)
        result.passed = passed and not error
        result.score = score if not error else 0.0
        result.failures = failures + ([f"执行异常: {error}"] if error else [])
        results.append(result)
    report = SuiteReport(suite=suite, results=results)
    if save:
        report.save()
    return report


def load_latest(suite: str) -> dict[str, Any] | None:
    directory = EVAL_DIR / suite
    if not directory.exists():
        return None
    files = sorted(directory.glob("*.json"))
    if not files:
        return None
    return json.loads(files[-1].read_text(encoding="utf-8"))


def compare(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """回归对比：pass_rate / latency / cost 的变化。"""
    b, c = baseline["summary"], candidate["summary"]
    return {
        "pass_rate": {"before": b["pass_rate"], "after": c["pass_rate"], "delta": round(c["pass_rate"] - b["pass_rate"], 3)},
        "p95_ms": {
            "before": b["latency"]["p95"],
            "after": c["latency"]["p95"],
            "delta": round(c["latency"]["p95"] - b["latency"]["p95"], 2),
        },
        "cost_per_task": {
            "before": b["cost"]["cost_per_task"],
            "after": c["cost"]["cost_per_task"],
            "delta": round(c["cost"]["cost_per_task"] - b["cost"]["cost_per_task"], 6),
        },
        "new_failures": sorted(set(c["failed_cases"]) - set(b["failed_cases"])),
        "fixed": sorted(set(b["failed_cases"]) - set(c["failed_cases"])),
    }


__all__ = [
    "CaseResult",
    "SuiteReport",
    "RuleJudge",
    "LLMJudge",
    "run_suite",
    "load_latest",
    "compare",
    "percentiles",
    "accuracy",
    "confusion_matrix",
    "keyword_hit",
    "EVAL_DIR",
]
