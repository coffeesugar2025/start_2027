# Business Domain

业务服务层负责 HR 领域规则，Agent 只能通过受控工具/服务调用它。当前 Repository 为内存演示实现；替换为 PostgreSQL 时保持 HRService 接口稳定，并为每个查询显式传入可信 tenant scope。
