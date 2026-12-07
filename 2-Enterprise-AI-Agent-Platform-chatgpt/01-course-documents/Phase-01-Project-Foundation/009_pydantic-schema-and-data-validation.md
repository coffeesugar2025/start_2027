# 009｜Pydantic Schema 与数据校验

## 1. 学习目标

使用 Pydantic 定义 API 和应用层数据契约。Schema 负责验证外部输入和序列化输出，不应直接替代领域规则或 ORM 实体。

## 2. 为什么 ORM 与 Schema 分离

ORM 面向数据库映射，Schema 面向数据交换。二者变化原因不同：

- 数据库可能有内部字段、关系和审计字段。
- API 不应暴露密码、内部状态或数据库实现细节。
- 同一个 ORM 实体可能对应多个不同的 API View。
- 输入校验与输出序列化要求不同。

## 3. Request / Response 示例

文件：`app/tenants/schemas.py`

```python
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TenantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(
        min_length=2,
        max_length=100,
        pattern=r"^[a-z0-9-]+$",
    )


class TenantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
```

`from_attributes=True` 允许从 ORM 对象读取属性。不要把 ORM 对象直接返回给客户端。

## 4. 校验策略

- 使用 `Field` 声明长度、范围和格式约束。
- 使用 `field_validator` 做字段级规范化或校验。
- 使用 `model_validator` 校验多个字段之间的关系。
- 对未知字段选择 `ignore` 或 `forbid`，安全敏感的输入通常更适合 `forbid`。
- 不要只依赖 Pydantic：数据库仍需唯一约束、外键和 CHECK 约束。

示例：

```python
from pydantic import BaseModel, ConfigDict


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
```

## 5. 不可信数据与规范化

请求中的文本、文件名、URL、工具参数都属于不可信输入。校验格式并不代表内容可信。对 URL 还要防范 SSRF；对文件要限制大小、类型和解析资源；对模型输出要使用明确的结构化 Schema 再执行后续动作。

不要把 Pydantic 校验成功等同于授权通过。

## 6. 错误响应

建议统一错误结构，例如：

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed",
    "request_id": "..."
  }
}
```

不要将数据库异常堆栈或内部 SQL 暴露给 API 客户端。详细异常写入受控日志，响应只返回稳定错误码和安全信息。

## 7. 验收标准

- [ ] Create、Update、Read Schema 分离。
- [ ] API 输出不直接暴露 ORM。
- [ ] 未知字段策略明确。
- [ ] 业务授权不依赖 Pydantic 校验替代。
- [ ] 数据库约束与应用校验相互补充。
- [ ] 错误响应不泄漏内部堆栈。

## 8. 下一节

下一节引入 Repository Pattern，将查询和持久化细节从应用服务中分离。
