"""Lazy LangChain 1.x model adapter. Mock mode is the default and requires no API key."""
from app.core.config import settings

class MockChatModel:
    def invoke(self, messages):
        return type("AIMessageLike", (), {"content": "当前运行在 Mock 模型模式。配置模型供应商后可启用真实模型调用。"})()

_model = None

def get_chat_model():
    global _model
    if _model is not None:
        return _model
    if settings.llm_provider != "openai":
        _model = MockChatModel()
        return _model
    if not settings.openai_api_key or not settings.openai_model:
        raise RuntimeError("LLM_PROVIDER=openai 时必须配置 OPENAI_API_KEY 和 OPENAI_MODEL")
    try:
        from langchain.chat_models import init_chat_model
    except ImportError as exc:
        raise RuntimeError("请安装 langchain-openai 以启用 OpenAI 模型") from exc
    _model = init_chat_model(settings.openai_model, model_provider="openai", api_key=settings.openai_api_key)
    return _model
