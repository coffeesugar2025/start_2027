# Agent Runtime

Supervisor 负责路由；专业 Agent 负责领域语言任务。生产版本应把 Agent 输出定义为 Pydantic schema，使用结构化输出和证据字段，并通过 LangGraph 条件边处理工具调用、审批、重试、超时和恢复。
