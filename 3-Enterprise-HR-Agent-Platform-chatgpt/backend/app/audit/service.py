from datetime import datetime, timezone
from uuid import uuid4

class AuditService:
    def __init__(self): self.events: list[dict] = []
    def record(self, actor: str, action: str, resource: str, outcome: str, metadata=None):
        event = {"event_id":str(uuid4()),"actor":actor,"action":action,"resource":resource,
                 "outcome":outcome,"metadata":metadata or {},"created_at":datetime.now(timezone.utc).isoformat()}
        self.events.append(event)
        return event
    def list_events(self): return list(self.events)
audit_service = AuditService()
