# 006｜Docker Compose 与基础设施环境

## 1. 学习目标

使用 Docker Compose 启动本地 PostgreSQL 和 Redis。容器用于统一开发依赖，不代表生产部署方案。生产环境还需要持久化、备份、访问控制、监控和高可用设计。

## 2. Compose 文件

文件：`deploy/docker-compose.yml`

```yaml
services:
  postgres:
    image: postgres:16
    environment:
      POSTGRES_DB: agent_platform
      POSTGRES_USER: app
      POSTGRES_PASSWORD: local-dev-only
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U app -d agent_platform"]
      interval: 5s
      timeout: 3s
      retries: 10

  redis:
    image: redis:7
    command: ["redis-server", "--appendonly", "yes"]
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 10

volumes:
  postgres_data:
  redis_data:
```

版本号仅是本教程的示例基线。实际工程应验证镜像版本、架构兼容性和安全公告，并在正式部署时进一步固定镜像 digest。

## 3. 启动与检查

```bash
docker compose -f deploy/docker-compose.yml up -d
docker compose -f deploy/docker-compose.yml ps
docker compose -f deploy/docker-compose.yml logs -f postgres
docker compose -f deploy/docker-compose.yml logs -f redis
```

连接信息：

```dotenv
DATABASE_URL=postgresql+asyncpg://app:local-dev-only@localhost:5432/agent_platform
REDIS_URL=redis://localhost:6379/0
```

本地密码仅用于开发。若端口已被占用，可调整宿主机端口映射，但容器内部端口不需要改变。

## 4. 健康检查与依赖顺序

容器进程启动不代表服务已经可用。应用启动时应有连接失败处理和有限重试策略；Compose 的 `healthcheck` 可以帮助本地服务编排判断依赖健康状态。

不要把“容器健康”当成业务系统健康。后续还需检查数据库连接、迁移版本、队列消费和应用自身 readiness。

## 5. 数据持久化与清理

命名 Volume 用于容器重建后保留本地数据。

```bash
docker compose -f deploy/docker-compose.yml down
```

以上命令保留命名卷。下面命令会删除卷和其中的数据，谨慎使用：

```bash
docker compose -f deploy/docker-compose.yml down -v
```

不要在不确认数据可丢弃时执行 `down -v`。

## 6. 本地环境安全

- 不将数据库端口暴露到公共网络。
- 不复用本地密码到 staging/production。
- 不把真实生产数据直接复制到本地。
- 定期更新基础镜像。
- 对本地 Volume 做清理前确认数据用途。

## 7. 验收标准

- [ ] PostgreSQL 容器健康。
- [ ] Redis 容器健康，`redis-cli ping` 返回 `PONG`。
- [ ] 应用可通过配置 URL 连接两个服务。
- [ ] 重启容器后本地持久化数据仍存在。
- [ ] 团队成员能用相同 Compose 文件启动环境。

## 8. 下一节

下一节连接 PostgreSQL，学习 SQLAlchemy 2.x Async Engine、Session 和事务边界。
