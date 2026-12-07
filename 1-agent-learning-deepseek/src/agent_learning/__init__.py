"""Agent 学习知识体系配套代码包。"""

from agent_learning.config import ARTIFACTS_DIR, DATA_DIR, ROOT, settings
from agent_learning.models import get_embeddings, get_model

__all__ = [
    "ROOT",
    "DATA_DIR",
    "ARTIFACTS_DIR",
    "settings",
    "get_model",
    "get_embeddings",
]

__version__ = "0.1.0"
