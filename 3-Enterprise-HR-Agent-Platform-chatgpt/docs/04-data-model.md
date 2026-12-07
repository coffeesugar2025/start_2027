# 数据模型与数据库设计

## 1. 核心实体关系

```mermaid
erDiagram
  TENANT ||--o{ USER : contains
  TENANT ||--o{ DEPARTMENT : owns
  DEPARTMENT ||--o{ EMPLOYEE : includes
  USER ||--o| EMPLOYEE : maps
  EMPLOYEE ||--o{ LEAVE_REQUEST : submits
  LEAVE_REQUEST ||--o{ APPROVAL : requires
  EMPLOYEE ||--o{ APPLICATION : candidate_or_employee
  JOB_REQUISITION ||--o{ APPLICATION : receives
  AGENT ||--o{ AGENT_RUN : executes
  CONVERSATION ||--o{ MESSAGE : contains
  KNOWLEDGE_DOCUMENT ||--o{ KNOWLEDGE_CHUNK : splits
  WORKFLOW_INSTANCE ||--o{ WORKFLOW_EVENT : records
```

## 2. 生产数据库建议 DDL

```sql
CREATE TABLE tenants (
  id UUID PRIMARY KEY,
  name VARCHAR(200) NOT NULL,
  status VARCHAR(30) NOT NULL DEFAULT 'active',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE users (
  id UUID PRIMARY KEY,
  tenant_id UUID NOT NULL REFERENCES tenants(id),
  external_subject VARCHAR(255) NOT NULL,
  email VARCHAR(320) NOT NULL,
  status VARCHAR(30) NOT NULL DEFAULT 'active',
  UNIQUE (tenant_id, external_subject), UNIQUE (tenant_id, email)
);
CREATE TABLE roles (
  id UUID PRIMARY KEY, tenant_id UUID NOT NULL REFERENCES tenants(id),
  code VARCHAR(80) NOT NULL, name VARCHAR(160) NOT NULL,
  UNIQUE (tenant_id, code)
);
CREATE TABLE user_roles (
  user_id UUID NOT NULL REFERENCES users(id), role_id UUID NOT NULL REFERENCES roles(id),
  PRIMARY KEY (user_id, role_id)
);
CREATE TABLE departments (
  id UUID PRIMARY KEY, tenant_id UUID NOT NULL REFERENCES tenants(id),
  parent_id UUID REFERENCES departments(id), code VARCHAR(80) NOT NULL,
  name VARCHAR(200) NOT NULL, UNIQUE (tenant_id, code)
);
CREATE TABLE employees (
  id UUID PRIMARY KEY, tenant_id UUID NOT NULL REFERENCES tenants(id),
  employee_no VARCHAR(80) NOT NULL, user_id UUID REFERENCES users(id),
  department_id UUID REFERENCES departments(id), manager_id UUID REFERENCES employees(id),
  full_name VARCHAR(200) NOT NULL, work_email VARCHAR(320), job_title VARCHAR(200),
  hire_date DATE, employment_status VARCHAR(30) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, employee_no)
);
CREATE TABLE leave_requests (
  id UUID PRIMARY KEY, tenant_id UUID NOT NULL REFERENCES tenants(id),
  employee_id UUID NOT NULL REFERENCES employees(id), leave_type VARCHAR(50) NOT NULL,
  start_date DATE NOT NULL, end_date DATE NOT NULL, reason TEXT,
  status VARCHAR(30) NOT NULL DEFAULT 'pending', idempotency_key VARCHAR(160),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (end_date >= start_date), UNIQUE (tenant_id, idempotency_key)
);
CREATE TABLE approvals (
  id UUID PRIMARY KEY, tenant_id UUID NOT NULL REFERENCES tenants(id),
  resource_type VARCHAR(80) NOT NULL, resource_id UUID NOT NULL,
  requester_id UUID NOT NULL REFERENCES users(id), reviewer_id UUID REFERENCES users(id),
  status VARCHAR(30) NOT NULL DEFAULT 'pending', decision_comment TEXT,
  decided_at TIMESTAMPTZ, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE knowledge_documents (
  id UUID PRIMARY KEY, tenant_id UUID NOT NULL REFERENCES tenants(id),
  title VARCHAR(500) NOT NULL, version VARCHAR(80) NOT NULL,
  status VARCHAR(30) NOT NULL, classification VARCHAR(30) NOT NULL,
  effective_at TIMESTAMPTZ, expires_at TIMESTAMPTZ, source_uri TEXT,
  UNIQUE (tenant_id, title, version)
);
CREATE TABLE knowledge_chunks (
  id UUID PRIMARY KEY, document_id UUID NOT NULL REFERENCES knowledge_documents(id),
  chunk_index INTEGER NOT NULL, content TEXT NOT NULL, embedding VECTOR,
  metadata JSONB NOT NULL DEFAULT '{}', UNIQUE (document_id, chunk_index)
);
CREATE TABLE agent_runs (
  id UUID PRIMARY KEY, tenant_id UUID NOT NULL REFERENCES tenants(id),
  conversation_id UUID, agent_name VARCHAR(120) NOT NULL,
  status VARCHAR(30) NOT NULL, input_hash VARCHAR(128), output_json JSONB,
  started_at TIMESTAMPTZ NOT NULL, finished_at TIMESTAMPTZ
);
CREATE TABLE audit_logs (
  id UUID PRIMARY KEY, tenant_id UUID NOT NULL REFERENCES tenants(id),
  actor_id UUID, action VARCHAR(160) NOT NULL, resource_type VARCHAR(100),
  resource_id VARCHAR(160), outcome VARCHAR(40) NOT NULL,
  metadata JSONB NOT NULL DEFAULT '{}', created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_employee_department ON employees(tenant_id, department_id);
CREATE INDEX idx_leave_status ON leave_requests(tenant_id, status, created_at);
CREATE INDEX idx_audit_created ON audit_logs(tenant_id, created_at DESC);
```

> 上述 DDL 是目标生产数据模型参考，当前演示运行时使用内存 Repository，Docker 中的 PostgreSQL 已提供但尚未将所有领域实体迁移到 SQLAlchemy 持久化。向量列需要启用 pgvector 扩展并按 embedding 维度定义。

## 3. 数据隔离

所有业务表必须带 tenant_id；应用查询必须由可信身份上下文注入 tenant_id，不允许客户端自行指定租户。可进一步使用 PostgreSQL Row Level Security。
