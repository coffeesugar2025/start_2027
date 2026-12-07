# Agent Console · 前端控制台

电商履约 + 企业运维综合案例的 Vue 3 Web 控制台，对接 `docs/API.md` 定义的 FastAPI 后端。

- 对话工作台：SSE 流式输出、工具调用卡片、人工审批（批准 / 拒绝 / 编辑参数）、节点事件折叠区
- 运维中心：告警列表、服务 SLO 卡片、一键带上下文跳到对话
- Trace：Span 树 + 横向瀑布 + 属性 JSON / 错误详情
- 评测看板：套件运行、指标卡、纯 SVG/CSS 环形图与延迟条形图、用例明细
- 知识库：混合检索、命中词高亮、文档 ACL / 版本 / 统计

界面为深色企业控制台风格，信息密度较高；窄屏侧边栏折叠，动效控制在 200ms。

## 技术栈

| 类别 | 选择 |
| --- | --- |
| 框架 | Vue 3.5 + TypeScript |
| 构建 | Vite 7（`@vitejs/plugin-vue`） |
| 路由 | vue-router 4 |
| 状态 | Pinia 3 |
| 网络 | 原生 `fetch`（无 axios） |
| 图表 | 纯 SVG / CSS（无图表库） |
| UI | 手写组件与设计令牌（无 Element / Ant 等组件库） |

运行时依赖只有 `vue`、`vue-router`、`pinia`；开发依赖只有 Vite / 插件 / TypeScript / vue-tsc。

## 环境要求

- Node.js >= 20.19（Vite 7 要求；本项目在 Node 24 上验证）
- 后端运行在 `http://127.0.0.1:8000`
- Windows 下如 `npm.ps1` 被执行策略禁用，使用 `npm.cmd`

## 安装

```powershell
cd apps/frontend
& "D:\app\nodejs\npm.cmd" install
```

> 受限沙箱禁止 npm 生命周期脚本创建子进程时，可追加
> `--ignore-scripts`（esbuild 的平台二进制由 optionalDependencies 提供，仍可构建），
> 并把 npm cache 指到仓库内目录：
> `npm.cmd install --ignore-scripts --cache ./.npm-cache`。

## 开发

```powershell
& "D:\app\nodejs\npm.cmd" run dev
```

访问 `http://127.0.0.1:5173`。开发服务器把 `/api` 代理到
`http://127.0.0.1:8000`（见 `vite.config.ts`），SSE 可直接穿过代理。

### 直连其它后端地址

在 `apps/frontend/.env.local` 中设置：

```dotenv
VITE_API_BASE=http://127.0.0.1:8000
```

设置后浏览器会直接请求该地址（不再走 Vite 代理），后端需要允许 CORS。
`VITE_API_BASE` 为空时使用相对路径 `/api/...`，即代理模式。

## 类型检查与构建

```powershell
& "D:\app\nodejs\npm.cmd" run type-check
& "D:\app\nodejs\npm.cmd" run build
```

- `type-check`：`vue-tsc --noEmit`，要求 0 错误。
- `build`：先类型检查，再执行 `scripts/build.mjs`。
  - 普通环境：标准 `vite build`，esbuild 压缩，产物在 `dist/`。
  - 若当前环境禁止 Node 子进程使用命名管道（esbuild 报 `spawn EPERM`），
    自动切换为纯 JS 降级构建（TypeScript 进程内转译、不压缩），产物仍然可用。
    降级构建依赖 Node >= 22.15 的 `module.registerHooks`；正常开发机可用
    `npm run build:standard` 强制标准构建。

预览产物（仍会代理 `/api`）：

```powershell
& "D:\app\nodejs\npm.cmd" run preview
# http://127.0.0.1:4173
```

## 与后端联调

1. 启动 FastAPI 后端（默认 `127.0.0.1:8000`）：

   ```powershell
   # 示例，具体命令以综合案例后端为准
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

2. 验证健康检查：

   ```powershell
   curl.exe http://127.0.0.1:8000/api/health
   ```

   顶部栏徽标会显示后端 `mode`（offline / online）与版本；失败显示“后端未连接”，点击可重试。

3. 身份与 RBAC：所有请求都会带 `X-User-Id`，顶栏可切换：

   | 用户 | 角色 | 场景 |
   | --- | --- | --- |
   | U-1001 | customer_service | 电商履约 |
   | U-2001 | ops_oncall | 企业运维 |
   | U-2002 | ops_admin | 企业运维 + 审批 |
   | U-3001 | finance_manager | 电商（退款审批） |
   | U-4001 | auditor | 只读全部 |

   切换用户后会重新拉取 `/api/me`、会话列表与各页面数据；后端返回 403 时页面会显示 RBAC 错误与重试按钮。

4. 对话 SSE：`POST /api/chat` 返回 `text/event-stream`。前端手写解析器支持
   `event:`、多行 `data:`、空行分隔与 CRLF；收到 `approval` 事件时暂停在审批卡片，
   提交 `POST /api/approvals/{id}` 后继续消费同一套事件（`meta/node/tool/message/done`）。

5. 联调检查清单：

   - `/api/sessions` 可新建 / 列表 / 详情 / 删除
   - 对话能收到 `meta → node → tool → message → done`
   - `approval` 场景：`approval_id` + `approver_role` + `reason` 正确，提交后继续出流
   - `/api/trace/{run_id}` 的 `spans[].start_ms / duration_ms` 可用于瀑布图
   - `/api/eval/latest?suite=...` 未运行时返回 404（前端显示空态，不报错）
   - `/api/ops/alerts` 的原始告警字段至少包含 `alert_id/service/title/severity/fired_at/status`
   - `/api/kb/search` 的 `snippet` 能被前端高亮命中词

## 目录结构

```
apps/frontend/
├─ index.html
├─ package.json
├─ package-lock.json
├─ tsconfig.json
├─ vite.config.ts                # /api 代理、构建配置
├─ public/
│  └─ favicon.svg
├─ scripts/
│  ├─ build.mjs                  # 标准构建 + 受限环境降级
│  └─ esbuild-shim.mjs           # 降级构建的进程内 esbuild 兼容层
└─ src/
   ├─ main.ts
   ├─ App.vue                    # 固定侧边栏 + 顶栏
   ├─ api/
   │  ├─ client.ts               # request<T>() + streamChat() 手写 SSE 解析
   │  └─ types.ts                # API 契约类型
   ├─ stores/
   │  ├─ app.ts                  # 健康检查 / 侧边栏
   │  └─ session.ts              # 用户、场景、会话、消息、审批、流式状态
   ├─ components/
   │  ├─ SidebarNav.vue
   │  ├─ UserSwitcher.vue
   │  ├─ MessageBubble.vue
   │  ├─ ToolCallCard.vue
   │  ├─ ApprovalCard.vue
   │  ├─ TraceWaterfall.vue
   │  ├─ MetricCard.vue
   │  └─ InlineText.vue
   ├─ views/
   │  ├─ ChatView.vue
   │  ├─ OpsView.vue
   │  ├─ TraceView.vue
   │  ├─ EvalView.vue
   │  └─ KbView.vue
   ├─ router/index.ts
   ├─ styles/theme.css           # 深色设计令牌与全局组件样式
   └─ utils/                     # 格式化 / Markdown / 错误文案 / 高亮
```

## 关键实现说明

- **SSE 解析**：`src/api/client.ts` 的 `streamChat()` 维护缓冲区，按 `\r\n\r\n | \n\n | \r\r`
  切分事件，逐行解析 `event:` / `data:`（多行 data 用 `\n` 拼接），JSON 解析失败时交给
  `onUnknown`，不会中断整个流。
- **错误处理**：`request()` 统一解析 `{"detail": "..."}`；每个页面都有 loading / empty /
  error 三态与重试；SSE 提前断开、HTTP 错误、审批接口 403 都有可见提示。
- **审批**：`ApprovalCard` 提供批准、拒绝、编辑参数后批准；编辑时在 textarea 中修改
  JSON 对象，提交前校验语法；提交期间禁用按钮，失败时恢复卡片并展示错误。
- **运行指标**：耗时来自客户端计时或 `done.duration_ms`；工具数按 `tool` 事件累计；
  token 优先取 `done.usage.total_tokens` / `done.tokens`，缺失时按字符本地估算并以 `≈` 标注。
- **Trace 瀑布**：以最小 `start_ms` 为基准，按 `duration_ms / 总跨度` 计算宽度，
  `kind` 映射固定颜色，错误 Span 标红；Span 树按 `parent_id` 递归缩进。
- **评测图表**：pass_rate 使用 SVG `stroke-dasharray` 环形图；p50/p95/p99 使用
  CSS 宽度条形图，均无第三方图表库。

## 已知限制

- 前端不内置任何 mock 数据；后端未启动时只显示错误/空态。
- `/api/trace/{run_id}` / `/api/eval/latest` 的 404 会被当作正常空态处理。
- 降级构建（受限沙箱）不压缩 JS/CSS，因此 `dist` 体积大于标准构建。
- 未实现 `/api/tasks` 长任务面板（API 契约中存在，但页面需求未包含）。
- 使用 History 路由部署到静态服务器时，需要配置 SPA fallback（所有未知路径回退到
  `index.html`）；Vite dev / preview 已内置该行为。
