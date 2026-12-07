"""全局配置：路径、离线/在线模式、模型选型。

设计原则
--------
1. **默认离线可跑**：没有任何 API Key 时，自动切换到确定性的本地模拟模型，
   保证 50+ 个 Notebook 在任何机器上都能从头执行到尾。
2. **一行切换真实模型**：在 `.env` 里填任意一家 Key（或设置 `AGENT_LEARN_OFFLINE=0`），
   所有 Notebook 通过 `get_model()` 拿到真实 ChatModel，代码零改动。
3. **路径与 cwd 解耦**：Notebook 可以用任意工作目录启动，统一从 `ROOT` 取数据。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
ARTIFACTS_DIR = ROOT / "artifacts"
NOTEBOOKS_DIR = ROOT / "notebooks"

# 允许 notebook 里 `import agent_learning` 之后即可用相对项目根路径
ENV_FILE = ROOT / ".env"
if ENV_FILE.exists():
    try:
        from dotenv import load_dotenv

        load_dotenv(ENV_FILE, override=False)
    except Exception:  # pragma: no cover - dotenv 是可选依赖
        pass

ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "kb").mkdir(parents=True, exist_ok=True)

_PROVIDER_ENV = {
    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1"),
    "deepseek": ("DEEPSEEK_API_KEY", "https://api.deepseek.com"),
    "anthropic": ("ANTHROPIC_API_KEY", None),
    "google_genai": ("GOOGLE_API_KEY", None),
    "ollama": ("OLLAMA_HOST", "http://localhost:11434"),
}

_DEFAULT_MODEL = {
    "openai": "gpt-4.1-mini",
    "deepseek": "deepseek-chat",
    "anthropic": "claude-sonnet-4-5",
    "google_genai": "gemini-2.5-flash",
    "ollama": "qwen3:8b",
}


def _detect_provider() -> str:
    forced = os.getenv("MODEL_PROVIDER", "").strip().lower()
    if forced in _PROVIDER_ENV:
        return forced
    for provider, (env, _) in _PROVIDER_ENV.items():
        if provider == "ollama":
            continue
        if os.getenv(env):
            return provider
    if os.getenv("OLLAMA_HOST"):
        return "ollama"
    return "offline"


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """运行期配置快照。"""

    provider: str
    offline: bool
    model: str
    fast_model: str
    reasoning_model: str
    temperature: float
    base_url: str | None

    @property
    def mode(self) -> str:
        return "offline（本地确定性模拟）" if self.offline else f"online（{self.provider}）"

    def describe(self) -> str:
        lines = [
            f"运行模式 : {self.mode}",
            f"主模型   : {self.model}",
            f"快模型   : {self.fast_model}",
            f"推理模型 : {self.reasoning_model}",
            f"项目根   : {ROOT}",
        ]
        return "\n".join(lines)


def build_settings() -> Settings:
    provider = _detect_provider()
    # 显式设置 AGENT_LEARN_OFFLINE 优先级最高
    explicit = os.getenv("AGENT_LEARN_OFFLINE")
    if explicit is None:
        offline = provider == "offline"
    else:
        offline = explicit.strip().lower() in {"1", "true", "yes", "on"}
        if offline:
            provider = "offline"
        elif provider == "offline":
            provider = os.getenv("MODEL_PROVIDER", "openai")

    default_model = _DEFAULT_MODEL.get(provider, "gpt-4.1-mini")
    base_url = os.getenv("MODEL_BASE_URL") or _PROVIDER_ENV.get(provider, (None, None))[1]
    return Settings(
        provider=provider,
        offline=offline,
        model=os.getenv("MODEL_NAME", default_model),
        fast_model=os.getenv("MODEL_FAST", default_model),
        reasoning_model=os.getenv("MODEL_REASONING", default_model),
        temperature=float(os.getenv("MODEL_TEMPERATURE", "0")),
        base_url=base_url,
    )


settings = build_settings()

__all__ = [
    "ROOT",
    "DATA_DIR",
    "ARTIFACTS_DIR",
    "NOTEBOOKS_DIR",
    "Settings",
    "settings",
    "build_settings",
]
