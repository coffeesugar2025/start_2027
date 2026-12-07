from dataclasses import dataclass
import re

@dataclass
class Document:
    doc_id: str
    title: str
    content: str
    source: str = "demo-policy"

class HRKnowledgeBase:
    """Deterministic lexical retrieval fallback; swap for pgvector/Qdrant + embeddings in production."""
    def __init__(self):
        self.documents = [
          Document("POL-001","年假政策","员工年假额度依据劳动合同、所在地法律和公司批准制度确定。员工应通过 HR 系统提交申请，并由授权主管审批。"),
          Document("POL-002","病假政策","病假申请应遵守所在地法律及公司制度。必要证明材料由 HR 根据适用规则核实。"),
          Document("POL-003","招聘公平政策","招聘决策应基于岗位相关能力和结构化标准。不得依据受保护特征进行筛选或差别对待。最终录用决定由授权招聘人员作出。"),
          Document("POL-004","员工数据隐私政策","员工个人信息仅可在合法、明确的业务目的和最小必要范围内访问、使用和披露。"),
          Document("POL-005","入职政策","入职流程包括身份与材料核验、合同流程、设备申请、账号开通和入职培训；敏感步骤需人工确认。"),
        ]
    def search(self, query: str, top_k: int = 3):
        terms = set(re.findall(r"[\w一-鿿]+", query.lower()))
        scored=[]
        for doc in self.documents:
            text=(doc.title+" "+doc.content).lower()
            score=sum(1 for term in terms if term and term in text)
            if score: scored.append((score,doc))
        scored.sort(key=lambda x:x[0], reverse=True)
        return [{"doc_id":d.doc_id,"title":d.title,"content":d.content,"score":s,"source":d.source} for s,d in scored[:top_k]]
knowledge_base = HRKnowledgeBase()
