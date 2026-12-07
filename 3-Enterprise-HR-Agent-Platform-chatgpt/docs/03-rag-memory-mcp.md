# RAG、Memory、MCP 与 Skills

## 1. RAG Pipeline

```mermaid
flowchart LR
  A[HR Policies / Handbook] --> B[Ingestion]
  B --> C[Parse + Normalize]
  C --> D[Chunk + Metadata]
  D --> E[Embedding]
  E --> F[(Vector Store)]
  Q[User Query] --> R[Query Rewrite]
  R --> S[ACL Filter]
  S --> T[Hybrid Retrieval]
  T --> U[Rerank]
  U --> V[Context Assembly]
  V --> W[Grounded Answer + Citations]
```

当前代码实现本地词项检索 fallback，包含虚构 HR 政策文档。生产接入需选择 pgvector/Qdrant 等向量存储、embedding 模型、reranker，并为每个 chunk 保存 tenant_id、document_id、version、classification、allowed_roles、effective_date、expiry_date。

## 2. Memory

- Short-term：当前 conversation_id 下最近若干轮对话。
- Long-term：经过用户知情、用途限制和保留策略管理的偏好/事实。
- Episodic：历史任务、审批结果、工具执行摘要（生产扩展）。
- Semantic：长期业务知识应优先进入受控知识库，而非随意写入个人记忆。

禁止把敏感员工数据、健康信息、薪酬、身份证件等默认写入长期记忆。需要支持查看、更正、删除、保留期限和访问审计。

## 3. MCP Gateway

当前 MCPGateway 提供工具目录和统一调用门面，使用 in-process demo transport，并明确不是完整 MCP 协议服务端。生产应采用官方 MCP SDK，定义 stdio/HTTP transport、OAuth、server allowlist、tool schema validation、tenant context、timeout、audit 和版本治理。

## 4. Skills

Skill 是可版本化的业务能力说明与流程规范，不等同于任意代码执行。每个 Skill 应有 id、version、owner、allowed_roles、input_schema、output_schema、instructions、evaluation_set 和 changelog。

## 5. 文档治理

知识文档必须有业务 owner、审批状态、生效日期、版本号和撤销机制。检索结果应展示来源标题、版本和引用片段；旧制度不得覆盖新制度。
