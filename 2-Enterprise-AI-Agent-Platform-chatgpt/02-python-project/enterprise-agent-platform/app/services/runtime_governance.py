"""Per-task execution deadline and LLM token/cost accounting helpers."""
from __future__ import annotations

import contextvars
import math
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Iterator


class RuntimeTaskTimeout(TimeoutError):
    """The durable task exceeded its configured wall-clock execution budget."""


class TokenBudgetExceeded(RuntimeError):
    """A model call would exceed the task's configured token budget."""


_deadline_var: contextvars.ContextVar[float | None] = contextvars.ContextVar(
    "agent_task_deadline", default=None
)
_tracker_var: contextvars.ContextVar["UsageTracker | None"] = contextvars.ContextVar(
    "agent_usage_tracker", default=None
)


def check_task_deadline() -> None:
    import time

    deadline = _deadline_var.get()
    if deadline is not None and time.monotonic() >= deadline:
        raise RuntimeTaskTimeout("Agent task execution deadline exceeded")


def remaining_model_timeout(max_seconds: float) -> float:
    import time

    deadline = _deadline_var.get()
    if deadline is None:
        return max_seconds
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise RuntimeTaskTimeout("Agent task execution deadline exceeded")
    return max(0.1, min(max_seconds, remaining))


def current_usage_callbacks() -> list[Any]:
    tracker = _tracker_var.get()
    return [tracker.callback] if tracker is not None else []


def current_model_output_limit(default: int) -> int:
    tracker = _tracker_var.get()
    return min(default, tracker.max_output_tokens) if tracker is not None else default


@contextmanager
def runtime_execution_context(timeout_seconds: float, tracker: "UsageTracker") -> Iterator[None]:
    import time

    deadline_token = _deadline_var.set(time.monotonic() + timeout_seconds)
    tracker_token = _tracker_var.set(tracker)
    try:
        check_task_deadline()
        yield
        check_task_deadline()
    finally:
        _tracker_var.reset(tracker_token)
        _deadline_var.reset(deadline_token)


@dataclass
class UsageRecord:
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    estimated_cost_usd: float | None


class UsageTracker:
    """Thread-safe budget guard and callback collector for one durable AgentTask.

    Prompt tokens are estimated conservatively from prompt character length for
    preflight reservation. Actual provider-reported usage replaces the estimate
    after each completed model call. A provider call is capped by max_output_tokens.
    """

    def __init__(
        self,
        *,
        token_budget: int,
        max_output_tokens: int,
        model: str,
        input_cost_per_1k: float | None,
        output_cost_per_1k: float | None,
        persist: Callable[[UsageRecord], None],
    ):
        self.token_budget = token_budget
        self.max_output_tokens = max_output_tokens
        self.model = model
        self.input_cost_per_1k = input_cost_per_1k
        self.output_cost_per_1k = output_cost_per_1k
        self.persist = persist
        self.input_tokens = 0
        self.output_tokens = 0
        self.total_tokens = 0
        self._reserved_tokens = 0
        self._reservations: dict[str, int] = {}
        self._lock = threading.RLock()
        self.callback = _build_callback_handler(self)

    def reserve(self, run_id: str, prompt_text: str) -> None:
        estimated_input = max(1, math.ceil(len(prompt_text) / 4))
        reservation = estimated_input + self.max_output_tokens
        with self._lock:
            if self.total_tokens + self._reserved_tokens + reservation > self.token_budget:
                raise TokenBudgetExceeded(
                    f"Task token budget ({self.token_budget}) would be exceeded by the next model call"
                )
            self._reservations[run_id] = reservation
            self._reserved_tokens += reservation

    def release(self, run_id: str) -> None:
        with self._lock:
            self._reserved_tokens -= self._reservations.pop(run_id, 0)

    def record(self, input_tokens: int, output_tokens: int) -> None:
        input_tokens = max(0, int(input_tokens))
        output_tokens = max(0, int(output_tokens))
        total = input_tokens + output_tokens
        cost = None
        if self.input_cost_per_1k is not None and self.output_cost_per_1k is not None:
            cost = (input_tokens * self.input_cost_per_1k +
                    output_tokens * self.output_cost_per_1k) / 1000.0
        record = UsageRecord(
            provider="openai", model=self.model, input_tokens=input_tokens,
            output_tokens=output_tokens, total_tokens=total, estimated_cost_usd=cost,
        )
        with self._lock:
            self.input_tokens += input_tokens
            self.output_tokens += output_tokens
            self.total_tokens += total
        self.persist(record)


def _flatten_prompt(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return "\n".join(_flatten_prompt(item) for item in value)
    content = getattr(value, "content", None)
    if content is not None:
        return _flatten_prompt(content)
    return str(value)


def _usage_from_response(response: Any) -> tuple[int, int]:
    input_tokens = output_tokens = 0
    generations = getattr(response, "generations", None) or []
    for group in generations:
        for generation in group:
            message = getattr(generation, "message", None)
            usage = getattr(message, "usage_metadata", None) or {}
            if usage:
                input_tokens = int(usage.get("input_tokens", 0) or 0)
                output_tokens = int(usage.get("output_tokens", 0) or 0)
                return input_tokens, output_tokens
    llm_output = getattr(response, "llm_output", None) or {}
    usage = llm_output.get("token_usage") or llm_output.get("usage") or {}
    input_tokens = int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0)
    output_tokens = int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0)
    return input_tokens, output_tokens


def _build_callback_handler(tracker: UsageTracker):
    try:
        from langchain_core.callbacks import BaseCallbackHandler
    except ImportError:  # Unit tests can exercise accounting without LangChain installed.
        BaseCallbackHandler = object  # type: ignore[assignment,misc]

    class UsageCallbackHandler(BaseCallbackHandler):
        raise_error = True

        def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
            tracker.reserve(str(run_id), _flatten_prompt(prompts))

        def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
            tracker.reserve(str(run_id), _flatten_prompt(messages))

        def on_llm_end(self, response, *, run_id, **kwargs):
            tracker.release(str(run_id))
            input_tokens, output_tokens = _usage_from_response(response)
            if input_tokens or output_tokens:
                tracker.record(input_tokens, output_tokens)

        def on_llm_error(self, error, *, run_id, **kwargs):
            tracker.release(str(run_id))

        def on_chat_model_end(self, response, *, run_id, **kwargs):
            self.on_llm_end(response, run_id=run_id, **kwargs)

        def on_chat_model_error(self, error, *, run_id, **kwargs):
            self.on_llm_error(error, run_id=run_id, **kwargs)

    return UsageCallbackHandler()
