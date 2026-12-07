# 部署与运维手册

## 1. 本地 Docker 部署

```bash
cp .env.example .env
docker compose up --build
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
docker compose up --build
```

## 2. 本地开发

Backend：Python 3.11+，在 `backend` 目录执行 `pip install -e '.[dev]'`，然后 `uvicorn app.main:app --reload`。

Frontend：Node.js 20+，在 `frontend` 执行 `npm install`、`npm run dev`。

## 3. 配置

`.env.example` 提供配置模板。默认 LLM_PROVIDER=mock，不会向外部模型服务发送数据。生产配置模型服务时需评估数据处理协议、区域、保留策略和供应商安全能力。

## 4. 健康检查与日志

- `/health`：进程健康检查。
- `/docs`：API schema。
- `/api/v1/observability/traces`：演示执行轨迹。
- `/api/v1/audit`：受限审计接口。

生产应接入 OpenTelemetry、Prometheus、Grafana、集中日志和告警；对 trace attributes 做 PII 过滤。

## 5. 备份恢复

PostgreSQL 使用定期全量 + WAL/PITR 策略；Redis 根据用途选择持久化。对象存储启用版本和生命周期策略。定期进行恢复演练。

## 6. 故障处理

| 现象 | 排查 |
|---|---|
| 前端无法连接 API | 检查 VITE_API_BASE_URL、CORS、容器网络 |
| 后端启动失败 | 检查 Python 版本、依赖安装、环境变量 |
| 数据库连接失败 | 检查 DATABASE_URL、端口、健康状态 |
| Agent 无法调用模型 | 默认 mock；配置 provider/key/model 后检查供应商连通性 |
| RAG 无结果 | 检查文档是否摄取、分块、ACL 和检索 query |
| 工具执行被拒绝 | 检查角色、工具 allowlist 和审批状态 |
