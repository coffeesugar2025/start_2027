from dataclasses import dataclass
from app.core.config import settings

@dataclass
class ModelRoute:
    task: str
    provider: str
    model: str
    reason: str

class ModelRouter:
    def route(self, task: str) -> ModelRoute:
        # Mock is the safe default. Add provider adapters here; never log secrets or raw sensitive prompts.
        if settings.llm_provider == "openai" and settings.openai_api_key and settings.openai_model:
            return ModelRoute(task,"openai",settings.openai_model,"configured provider")
        return ModelRoute(task,"mock","deterministic-hr-assistant","local demo mode; no external LLM call")
model_router=ModelRouter()
