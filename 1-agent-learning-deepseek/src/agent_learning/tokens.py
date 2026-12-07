"""Token 计数与预算工具（离线可用，不依赖联网下载 BPE 文件）。"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import Any

from agent_learning.config import ARTIFACTS_DIR

_CJK = re.compile(r"[\u4e00-\u9fff]")
_CACHE = ARTIFACTS_DIR / ".tiktoken"
_CACHE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(_CACHE))


@lru_cache(maxsize=1)
def _encoder():
    try:
        import tiktoken

        return tiktoken.get_encoding("cl100k_base")
    except Exception:  # 无网络 / 无缓存时降级
        return None


def count_tokens(text: str) -> int:
    """精确（tiktoken 可用时）或估算的 token 数。"""
    if not text:
        return 0
    enc = _encoder()
    if enc is not None:
        try:
            return len(enc.encode(text))
        except Exception:  # pragma: no cover
            pass
    cjk = len(_CJK.findall(text))
    other = len(text) - cjk
    return int(cjk * 1.0 + other / 3.6) + 1


def count_message_tokens(messages: list[Any]) -> int:
    total = 0
    for msg in messages:
        content = getattr(msg, "content", msg)
        if isinstance(content, list):
            content = " ".join(str(part) for part in content)
        total += count_tokens(str(content)) + 4  # 每条消息的角色/分隔开销
    return total


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    if count_tokens(text) <= max_tokens:
        return text
    enc = _encoder()
    if enc is not None:
        return enc.decode(enc.encode(text)[:max_tokens])
    ratio = max_tokens / max(count_tokens(text), 1)
    return text[: max(int(len(text) * ratio), 1)]


def fits_budget(text: str, budget: int, reserve: int = 0) -> bool:
    return count_tokens(text) + reserve <= budget


def estimate_cost(input_tokens: int, output_tokens: int, price_in: float, price_out: float) -> float:
    """price 单位：美元 / 1M tokens。"""
    return input_tokens / 1_000_000 * price_in + output_tokens / 1_000_000 * price_out


__all__ = [
    "count_tokens",
    "count_message_tokens",
    "truncate_to_tokens",
    "fits_budget",
    "estimate_cost",
]
