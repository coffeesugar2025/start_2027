
# 043 Tool Platform：总体架构与设计原则

## 1. 学习目标

本节进入 Phase 3：Tool Platform。

完成后应能够：

- 设计统一的 Tool Platform；
- 区分 Tool Definition、Tool Registry、Tool Gateway 和 Tool Adapter；
- 理解工具注册、发现、授权和执行的关系；
- 设计多租户工具平台；
- 为 MCP 接入建立基础架构。

## 2. 为什么需要 Tool Platform

Agent 的能力不仅来自模型，还来自外部工具。

例如企业 IT Incident Investigation Platform：

- 查询监控指标；
- 查询日志；
- 查询 CMDB；
- 查询工单；
- 创建工单；
- 发送告警；
- 执行经过审批的运维操作。

如果每个 Agent 都自己实现这些能力，就会造成：

- 工具重复开发；
- 授权规则分散；
- 参数定义不一致；
- 审计标准不统一；
- 版本管理困难；
- 工具执行无法集中治理。

因此需要统一 Tool Platform。

## 3. 总体架构

```text id="p2b9zr"
                 Agent Graph
                     |
                 Tool Gateway
                     |
              Authorization
                     |
               Tool Registry
                     |
              Tool Definition
                     |
               Tool Runtime
                     |
        +------------+------------+
        |            |            |
    Local Tool    HTTP Tool     MCP Tool
        |            |            |
    Python Code  REST API    MCP Server
```

核心组件：

| 组件 | 职责 |
|---|---|
| Tool Definition | 描述工具能力和契约 |
| Tool Registry | 管理工具注册和发现 |
| Tool Gateway | 执行授权、验证和统一调用 |
| Tool Runtime | 管理调用生命周期 |
| Tool Adapter | 适配具体工具实现 |
| Tool Audit | 记录工具调用与安全决策 |

## 4. Tool 与 Function 的区别

普通 Python Function：

```python id="1ax2ce"
def query_ticket(ticket_id: str):
    ...
```

它只是代码中的一个函数。

Tool 是具有明确业务契约和治理信息的能力单元。

一个 Tool 至少需要描述：

- tool_id；
- name；
- description；
- input_schema；
- output_schema；
- version；
- tenant_scope；
- permission；
- timeout；
- retry_policy；
- implementation_type；
- status。

因此 Tool 不等于 Function。

Function 可以作为 Tool 的实现方式之一。

## 5. Tool Definition 与 Tool Implementation

必须分离定义与实现。

例如：

```text id="9w17xh"
Tool Definition
    |
    +-- tool_id: incident.query
    +-- version: 1.0.0
    +-- input_schema
    +-- output_schema
    +-- permission
    +-- timeout
    |
Tool Implementation
    |
    +-- IncidentQueryAdapter
    +-- Monitoring API
    +-- CMDB API
```

Definition 是可管理的契约。

Implementation 是实际执行代码或远程服务。

不能将 Python 函数对象直接序列化到 AgentVersion 中。

## 6. 工具分类

建议按照实现方式分类：

| 类型 | 说明 |
|---|---|
| LOCAL | 平台内部 Python 工具 |
| HTTP | 外部 REST API |
| MCP | MCP Server 提供的工具 |
| WORKFLOW | 调用另一个受治理的工作流 |
| SCRIPT | 隔离运行环境中的受控脚本 |

SCRIPT 类型需要额外沙箱和资源限制，不能直接执行不可信任的任意代码。

## 7. 工具生命周期

```text id="j3s0bk"
DRAFT
  |
VALIDATING
  |
REGISTERED
  |
ACTIVE
  |
DEPRECATED
  |
DISABLED
```

工具状态变化必须有权限和审计。

禁用工具后，新的执行不能继续解析它。

对于已经运行的执行，需要明确策略：

- 立即终止；
- 允许已启动调用完成；
- 或在下一次调用前停止。

不能让状态变更行为含糊不清。

## 8. 多租户设计

工具可分为：

- PLATFORM：平台级工具；
- TENANT：租户自定义工具；
- PRIVATE：特定 Agent 或业务范围工具。

工具解析时必须结合 tenant_id。

建议使用唯一约束：

```text id="4dfx80"
(scope_type, scope_id, tool_key, version)
```

平台级工具不能被租户同名工具静默覆盖。

如果允许租户自定义别名，必须使用显式命名空间。

## 9. Tool Gateway 的职责

Tool Gateway 是唯一允许 Agent 调用外部工具的入口。

应统一处理：

- 工具解析；
- 租户隔离；
- 身份认证；
- 执行期授权；
- Schema 验证；
- 超时；
- 限流；
- 幂等；
- 审计；
- 结果脱敏；
- 错误分类。

Agent Node 不应该直接访问底层 HTTP Client 或数据库连接。

## 10. Tool Platform 与 MCP

MCP 是工具能力接入协议之一。

MCP 不应取代平台自己的 Tool Definition 和权限体系。

建议架构：

```text id="39zt5p"
Agent
  |
Tool Gateway
  |
Platform Tool Registry
  |
MCP Adapter
  |
MCP Client
  |
MCP Server
  |
External System
```

这样平台能够统一治理本地工具和 MCP 工具。

## 11. 安全设计

需要考虑：

- 工具来源可信度；
- 输入参数验证；
- SecretResolver；
- 租户隔离；
- 网络出口限制；
- SSRF 防护；
- 超时与响应体限制；
- 权限最小化；
- 审计；
- 工具版本固定。

尤其需要防止 MCP Server 或 HTTP Tool 被利用访问内网敏感地址。

## 12. 测试设计

- 工具定义可以校验。
- 不同租户工具隔离。
- 平台级工具不可被静默覆盖。
- 禁用工具无法被新执行解析。
- Agent 只能通过 Gateway 调用。
- 工具执行经过授权。
- Tool Adapter 异常不会泄露 Secret。
- MCP 工具可以统一转换为平台 Tool Contract。

## 13. 验收标准

- Tool Definition 与 Implementation 分离。
- Registry 与 Gateway 职责分离。
- 所有工具调用经过 Gateway。
- 多租户工具具有明确作用域。
- MCP 作为 Adapter 接入。
- 工具生命周期可管理、可审计。

## 14. 本节总结

Tool Platform 是 Agent 与企业系统之间的能力管理平台。

统一定义、发现、授权、执行和审计，才能支持工具规模化接入。
