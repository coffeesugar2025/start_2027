# 003｜项目目录结构与工程规范

## 1. 学习目标

本节建立稳定的代码组织方式。目录结构不是为了追求“分层越多越好”，而是为了让业务规则、基础设施和协议适配彼此隔离。

## 2. 推荐目录

```text
app/
├── main.py
├── api/
│   ├── routers/
│   ├── dependencies/
│   └── schemas/
├── application/
│   ├── services/
│   └── dto/
├── domain/
│   ├── entities/
│   ├── enums/
│   ├── errors/
│   └── protocols/
├── database/
│   ├── base.py
│   ├── session.py
│   ├── models/
│   └── repositories/
├── core/
│   ├── config.py
│   ├── logging.py
│   └── exceptions.py
└── integrations/
tests/
migrations/
deploy/
docs/
```

这是 Phase 1 的基础骨架。随着后续 Phase 开始，再增加 `registry/`、`runtime/`、`scheduler/`、`tools/` 等业务模块。

## 3. 依赖方向

推荐依赖方向：

```text
API -> Application -> Domain
             |
             v
       Repository Protocol
             ^
             |
Infrastructure Implementation
```

- Domain 不导入 FastAPI、SQLAlchemy 或 Redis。
- Application 编排用例，通过接口访问外部能力。
- Infrastructure 实现数据库、队列、HTTP 等接口。
- API 负责 HTTP 请求与响应转换，不承载复杂业务规则。

这不是要求所有类都必须创建 Protocol。只有在存在替换需求、边界价值或测试隔离价值时，才抽象接口。

## 4. 模块组织原则

### 4.1 按业务能力组织

随着系统变大，优先按业务能力组织，而不是建立一个巨大 `utils/`：

```text
app/
├── registry/
├── task_management/
├── execution/
├── scheduler/
└── governance/
```

每个模块可包含 `domain.py`、`schemas.py`、`repository.py`、`service.py` 等，但不必机械统一。

### 4.2 避免循环依赖

常见问题：

- `services` 互相导入。
- ORM Model 直接导入 API Schema。
- 一个 `common.py` 成为所有模块的依赖中心。

解决方法是把稳定契约放到合适的低层模块，使用依赖注入传入实现，避免通过运行时局部导入掩盖结构问题。

## 5. 命名规范

- 模块、函数、变量：`snake_case`
- 类：`PascalCase`
- 常量：`UPPER_SNAKE_CASE`
- 类型别名：表达业务语义
- 文件名：简短、明确、全小写

避免 `manager.py`、`helper.py`、`common.py` 这类无法表达职责的泛化命名，除非作用范围足够清晰。

## 6. 一个最小业务模块示例

```text
app/tenants/
├── __init__.py
├── schemas.py
├── repository.py
├── service.py
└── router.py
```

`schemas.py` 定义输入输出契约；`repository.py` 负责数据访问；`service.py` 实现创建租户等用例；`router.py` 将 HTTP 请求映射到应用服务。

## 7. 文档与代码同步

每个模块至少说明：

- 模块职责
- 对外接口
- 依赖的其他模块
- 持久化的数据
- 关键状态转换
- 如何运行测试

架构发生变化时，同步更新 README 或架构文档，避免文档长期描述旧系统。

## 8. 验收标准

- [ ] 目录能清楚区分 API、Application、Domain、Infrastructure。
- [ ] Domain 不依赖 FastAPI/SQLAlchemy。
- [ ] 模块命名能表达业务职责。
- [ ] 不存在明显循环导入。
- [ ] 新模块有清晰的对外接口和依赖说明。

## 9. 下一节

下一节设计配置管理，区分本地、测试和生产环境，并明确敏感配置的生命周期。
