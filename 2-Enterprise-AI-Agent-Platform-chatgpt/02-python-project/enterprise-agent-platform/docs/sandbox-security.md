# Sandbox 与安全执行（v0.9.0）

## 威胁模型与默认策略

Agent 生成的代码、模型给出的命令参数、外部文档和工具返回值都视为不可信输入。执行能力默认关闭：`SANDBOX_ENABLED=false`。没有开启沙箱、镜像未按 SHA-256 digest 固定、Docker CLI 不可用时，执行器拒绝启动。

当前实现仅支持 Python 源码，不接受 shell command、任意可执行文件、任意宿主机路径或 Docker 参数。代码通过 stdin 传入 `python -I -S -B -`，不经过 shell。执行容器设置：

- `--pull=never`：禁止执行链路隐式拉取镜像，镜像必须由受控部署流程预置。
- `--network none`：禁止容器网络
- `--read-only`：容器根文件系统只读
- `--cap-drop=ALL`、`no-new-privileges`：移除 Linux capabilities，禁止提权
- 非 root UID/GID `65532:65532`
- PID、内存、CPU 上限
- `/tmp` 和 `/workspace` 使用有容量限制的 tmpfs，并启用 `noexec,nosuid`
- 运行超时后尝试通过 cidfile 定位并 kill 容器
- 源码长度、超时、输出长度均有上限

不挂载宿主机目录、不挂载 Docker socket、不传递宿主机环境变量或密钥。

## 配置

```dotenv
SANDBOX_ENABLED=false
SANDBOX_RUNTIME=docker
# 开启前必须替换成可信仓库中的不可变 digest
SANDBOX_IMAGE=registry.example.com/agent-python@sha256:<64-hex-digest>
SANDBOX_TIMEOUT_SECONDS=10
SANDBOX_MEMORY_LIMIT=256m
SANDBOX_CPU_LIMIT=1.0
SANDBOX_PIDS_LIMIT=64
SANDBOX_OUTPUT_LIMIT_BYTES=65536
```

`DockerPythonSandbox.execute_python(source)` 是服务端内部接口，不暴露给模型直接传入 Docker 参数。调用方仍须在 Tool Gateway / RBAC 层做租户、任务、审批和速率限制。

## 运行示例

```python
from app.services.sandbox import DockerPythonSandbox

result = await DockerPythonSandbox().execute_python("print(1 + 1)")
print(result.as_dict())
```

本地执行需要 Docker daemon 和已拉取的 digest 镜像。执行器不自动拉取镜像，避免把不可信代码执行链路和镜像下载权限耦合。

## 安全边界与生产升级

Docker 容器隔离不是绝对安全边界，尤其是共享宿主机 Docker daemon 的部署。高风险多租户生产场景应把执行器部署为独立服务/节点，优先采用 gVisor 或 Kata Containers；配合镜像签名与准入、seccomp/AppArmor、只读根文件系统、出站网络策略、租户配额、并发队列、审计、恶意样本测试和定期内核更新。不要把 Docker socket 暴露给 Agent/API 容器。

本版本没有提供任意 shell、浏览器、宿主机文件系统或网络访问，也没有自动把该执行器接入 Agent Tool Registry；接入前必须先定义具体业务工具的输入/输出 Schema、权限、审批等级和审计事件。

## 验收范围

自动化测试验证默认拒绝、digest 固定、Docker 命令安全参数、源码长度限制。测试不会执行真实 Docker 容器；真实 daemon、镜像拉取、资源限制和超时 kill 需要在隔离测试节点验收。容器 runtime 配置不是通过单元测试即可证明的安全保证。
