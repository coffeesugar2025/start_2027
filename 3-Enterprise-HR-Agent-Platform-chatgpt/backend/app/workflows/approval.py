from uuid import uuid4
from datetime import datetime, timezone

class ApprovalService:
    def __init__(self): self.requests={}
    def create(self, requester, action, payload):
        aid=f"APR-{uuid4().hex[:10].upper()}"
        item={"approval_id":aid,"requester":requester,"action":action,"payload":payload,
              "status":"pending","created_at":datetime.now(timezone.utc).isoformat(),"decision_by":None}
        self.requests[aid]=item; return item
    def decide(self, approval_id, reviewer, decision, comment=""):
        item=self.requests.get(approval_id)
        if not item: return None
        if item["status"] != "pending": raise ValueError("approval already decided")
        if decision not in {"approved","rejected"}: raise ValueError("invalid decision")
        item.update(status=decision,decision_by=reviewer,comment=comment); return item
approval_service=ApprovalService()
