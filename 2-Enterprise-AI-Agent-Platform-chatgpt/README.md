# Enterprise AI Agent Platform — Full Learning & Engineering Package

本交付包分为两部分：150 篇独立课程文档，以及可编译、可运行测试的 Python 工程。

## 目录

```text
Enterprise-AI-Agent-Platform-Full/
├── README.md
├── 01-course-documents/
│   ├── 00-Course-Catalog/
│   ├── Phase-01-Project-Foundation/ ... Phase-12-Integrated-Project/
│   └── course-manifest.json
└── 02-python-project/
    └── enterprise-agent-platform/
        ├── app/
        ├── migrations/
        ├── tests/
        ├── deploy/
        ├── observability/
        ├── pyproject.toml
        └── README.md
```

## 第一部分：课程文档

- 全局编号：001–150
- 独立 Markdown 教程：150 篇
- 课程总目录：`01-course-documents/00-Course-Catalog/000_001-150-course-catalog.md`
- 课程编号连续性：通过
- 重复编号：0
- 缺失编号：0
- Markdown 一级标题、代码围栏、正文长度基础检查：通过

课程批次：

| 批次 | 编号 | 篇数 |
|---|---:|---:|
| 01 | 001–015 | 15 |
| 02 | 016–030 | 15 |
| 03 | 031–045 | 15 |
| 04 | 046–060 | 15 |
| 05 | 061–075 | 15 |
| 06 | 076–090 | 15 |
| 07 | 091–105 | 15 |
| 08 | 106–120 | 15 |
| 09 | 121–135 | 15 |
| 10 | 136–150 | 15 |

注意：课程文档的结构和文件完整性检查通过，不代表每个示例都已在生产环境运行。部分新补章节采用统一工程教学结构，并明确标注外部 SDK/服务需按锁定版本接入验证。

## 第二部分：Python 工程

工程目录：`02-python-project/enterprise-agent-platform/`

主要内容：FastAPI 应用、Agent Runtime、Tool/MCP Gateway、Knowledge/Memory、Runtime Governance、数据库迁移、Docker Compose、Kubernetes 部署样例、Prometheus/OpenTelemetry 配置和测试。

### 本次执行的验证

- `python -m compileall -q app migrations tests scripts`：通过
- `python -m pytest -q`：53 passed，7 skipped，0 failed
- ZIP CRC：最终打包时再次验证

7 项跳过测试涉及未安装的 LangGraph/PostgresSaver 依赖，以及需要专用 PostgreSQL 测试数据库的集成场景。它们没有被计作通过。需要在配置 `TEST_POSTGRES_URL` 并安装相应依赖后再执行完整集成验收。

## Windows 启动提示

在 PowerShell 中进入工程目录：

```powershell
cd .\02-python-project\enterprise-agent-platform
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e ".[dev]"
Copy-Item .env.example .env
```

然后根据 `.env` 配置 PostgreSQL、Redis 和模型供应商参数。启动本地依赖可参考 `docker-compose.yml` 与项目 README。不要将真实密钥提交到代码库。

## 交付边界

本包包含完整 150 篇课程文档与现有 v0.11.0 Python 工程基线。课程资料的完整性检查与 Python 单元测试结果分别报告；7 项外部集成测试仍需在具备依赖服务的环境中完成。不得将其理解为已经部署到生产环境或完成生产验收。
