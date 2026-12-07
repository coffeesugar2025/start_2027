from collections import defaultdict, deque
from datetime import datetime, timezone

class MemoryService:
    """Demo short-term conversation memory; production persistence must be tenant-scoped and consent-aware."""
    def __init__(self, max_messages=20):
        self._messages=defaultdict(lambda:deque(maxlen=max_messages))
        self._long_term=defaultdict(list)
    def add_message(self, conversation_id, role, content):
        self._messages[conversation_id].append({"role":role,"content":content,"at":datetime.now(timezone.utc).isoformat()})
    def get_messages(self, conversation_id): return list(self._messages[conversation_id])
    def save_fact(self, user_id, fact, purpose):
        self._long_term[user_id].append({"fact":fact,"purpose":purpose,"at":datetime.now(timezone.utc).isoformat()})
    def get_facts(self, user_id): return list(self._long_term[user_id])
    def clear_conversation(self, conversation_id): self._messages.pop(conversation_id,None)
memory_service=MemoryService()
