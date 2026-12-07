"""模型工厂：一个入口，同时支持「离线确定性模拟」与「真实厂商模型」。

Notebook 里统一这样写::

    from agent_learning import get_model
    model = get_model()                      # 跟随 .env 自动选择
    model = get_model("fast")                # 便宜快模型
    model = get_model(script=[...])          # 离线模式下指定脚本

在线模式下等价于 ``init_chat_model(...)``，代码无需改动。
"""

from __future__ import annotations

from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel

from agent_learning.config import settings
from agent_learning.offline import FakeChatModel, HashingEmbeddings

# 粗略的模型档案，用于第 3 章「选型 / 路由 / 成本」演示（单位：美元 / 1M tokens）
MODEL_CATALOG: dict[str, dict[str, Any]] = {
    "gpt-4.1-mini": {
        "provider": "openai",
        "input": 0.40,
        "output": 1.60,
        "context": 1_000_000,
        "strengths": ["通用", "工具调用稳定", "结构化输出"],
        "tier": "balanced",
    },
    "gpt-4.1": {
        "provider": "openai",
        "input": 2.00,
        "output": 8.00,
        "context": 1_000_000,
        "strengths": ["复杂推理", "长上下文"],
        "tier": "premium",
    },
    "deepseek-chat": {
        "provider": "deepseek",
        "input": 0.28,
        "output": 0.42,
        "context": 128_000,
        "strengths": ["中文", "性价比"],
        "tier": "cheap",
    },
    "deepseek-reasoner": {
        "provider": "deepseek",
        "input": 0.28,
        "output": 0.42,
        "context": 128_000,
        "strengths": ["推理", "数学"],
        "tier": "reasoning",
    },
    "claude-sonnet-4-5": {
        "provider": "anthropic",
        "input": 3.00,
        "output": 15.00,
        "context": 200_000,
        "strengths": ["长文写作", "代码", "工具调用"],
        "tier": "premium",
    },
    "gemini-2.5-flash": {
        "provider": "google_genai",
        "input": 0.30,
        "output": 2.50,
        "context": 1_000_000,
        "strengths": ["多模态", "长上下文", "低延迟"],
        "tier": "balanced",
    },
    "qwen3:8b": {
        "provider": "ollama",
        "input": 0.0,
        "output": 0.0,
        "context": 32_000,
        "strengths": ["本地部署", "数据不出域"],
        "tier": "local",
    },
}

_ROLE_TO_SETTING = {
    "default": "model",
    "main": "model",
    "fast": "fast_model",
    "cheap": "fast_model",
    "reasoning": "reasoning_model",
    "judge": "reasoning_model",
}


def _offline_model(**kwargs: Any) -> FakeChatModel:
    allowed = {k: v for k, v in kwargs.items() if k in FakeChatModel.model_fields}
    return FakeChatModel(**allowed)


def get_model(
    role: str = "default",
    *,
    temperature: float | None = None,
    model: str | None = None,
    **kwargs: Any,
) -> BaseChatModel:
    """获取 ChatModel。

    Parameters
    ----------
    role:
        ``default`` / ``fast`` / ``reasoning`` 等逻辑角色，映射到不同模型。
    temperature:
        覆盖默认温度。
    model:
        显式指定模型名（在线模式生效）。
    **kwargs:
        离线模式可传 ``script`` / ``rules`` / ``smart`` / ``default_reply``；
        在线模式直接透传给 ``init_chat_model``（如 ``max_tokens``、``timeout``）。
    """
    if settings.offline:
        script = kwargs.pop("script", None)
        rules = kwargs.pop("rules", None)
        smart = kwargs.pop("smart", True)
        default_reply = kwargs.pop("default_reply", None)
        offline_kwargs: dict[str, Any] = {"smart": smart}
        if script is not None:
            offline_kwargs["script"] = list(script)
            offline_kwargs["smart"] = False
        if rules is not None:
            offline_kwargs["rules"] = list(rules)
        if default_reply is not None:
            offline_kwargs["default_reply"] = default_reply
        return _offline_model(**offline_kwargs)

    from langchain.chat_models import init_chat_model

    field = _ROLE_TO_SETTING.get(role, "model")
    model_name = model or getattr(settings, field)
    extra: dict[str, Any] = {"temperature": settings.temperature if temperature is None else temperature}
    if settings.base_url and settings.provider in {"openai", "deepseek"}:
        extra["base_url"] = settings.base_url
    extra.update(kwargs)
    return init_chat_model(model_name, model_provider=settings.provider, **extra)


def get_embeddings(role: str = "default") -> Embeddings:
    """获取 Embeddings。离线用哈希向量；在线优先 OpenAI / Gemini。"""
    if settings.offline:
        return HashingEmbeddings(dim=384)
    if settings.provider in {"openai"}:
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(model="text-embedding-3-small")
    if settings.provider == "google_genai":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        return GoogleGenerativeAIEmbeddings(model="models/text-embedding-004")
    # deepseek / anthropic / ollama 默认没有稳定 embedding，回退本地哈希向量
    return HashingEmbeddings(dim=384)


def describe(model: BaseChatModel | None = None) -> str:
    """打印当前模型与运行模式，Notebook 第一个 cell 常用。"""
    model = model or get_model()
    return f"{settings.describe()}\n实例类型 : {type(model).__name__}"


__all__ = ["MODEL_CATALOG", "get_model", "get_embeddings", "describe"]
