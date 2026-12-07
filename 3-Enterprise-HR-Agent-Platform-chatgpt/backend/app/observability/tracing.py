from datetime import datetime, timezone
from uuid import uuid4

class TraceStore:
    def __init__(self): self.traces=[]
    def record(self, agent, status, duration_ms=0, metadata=None):
        row={"trace_id":str(uuid4()),"agent":agent,"status":status,"duration_ms":duration_ms,
             "metadata":metadata or {},"created_at":datetime.now(timezone.utc).isoformat()}
        self.traces.append(row); return row
    def list(self): return list(self.traces)
trace_store=TraceStore()
