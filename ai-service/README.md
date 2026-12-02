# ResumeFlow AI 服务

承载 pi-agent 运行时的 Node.js 旁路服务。FastAPI 通过 HTTP/NDJSON 调用它，并保留认证、数据库、校验与计费（架构总览见 `docs/PROJECT-OVERVIEW.md` §7）。

## 核心能力与契约

- 独立无状态进程：每轮请求创建内存级 `SessionManager.inMemory()`，用完即弃，可水平扩展。
- 端点：
  - `GET /health`：进程存活检查（公开，不暴露运行模式）
  - `GET /v1/contracts`：超时与请求体上限自述，供后端启动自检核对
  - `POST /v1/chat`：多轮对话，返回 NDJSON 事件流（`start` / `phase` / `delta` / `thinking` / `tool` / `result` / `error`）
  - `POST /v1/task`：一次性结构化任务（`generate_resume` / `import_resume` / `chat_summary`），返回 NDJSON 事件流并在 `result` 附带 token 用量
  - `/v1/catalog/*` 与 `/v1/byok/remote-models`：模型目录 CRUD、探活、models.dev 补全、查余额/套餐用量、路由组与 BYOK 远端模型拉取
- 服务间鉴权：静态令牌（`Authorization: Bearer <token>` 或 `x-ai-service-token`），回调 FastAPI 时附带回合票据（`x-turn-ticket`）。
- 工具白名单（5 个常驻 + 1 个可选，禁用 `read`/`bash`/`edit`/`write`）：`update_resume`、`ask_user`、`search_library`、`save_library`、`use_skill`，配置 `SEARCH_PROVIDER` + `SEARCH_API_KEY` 后额外注册 `web_search`。
- 双 Provider 模式：`PI_PROVIDER=faux`（默认，无网络、确定性演示与单测）或 `PI_PROVIDER=real`（读取 `.pi-agent/models.json`）。

## 对话内技能（/诊断 · /JD匹配 · /重写经历 · /润色 · /翻译 · /开场白）

六个内置技能定义在 `src/skills.ts`。前端点技能卡或输入 `/名称` 时，由 `extractSkillCommand()` 在服务端把技能正文按需注入本轮系统提示词；自然语言触发时，模型通过 `use_skill` 工具按需取用。两者最终走同一条写入链路：`update_resume` → FastAPI 校验（含数值防幻觉）→ 待确认变更。详见 `docs/ai/resume-agent.md`。

## 多模态图片输入

求职者上传简历图片/截图后，FastAPI 代理把 MinIO/OSS 对象转为 base64 `ImageContent[]` 经 `images` 字段传入；`server.ts` 经 `session.prompt(text, { images })` 附加给模型，模型走相同的 `update_resume` 与待确认链路。

- 模型须在 `models.json` 声明 `"input": ["text", "image"]`，否则 provider 会静默丢弃图片块；后端也会前置校验多模态能力，不支持时直接报错。
- 请求体上限由 `AI_BODY_LIMIT_MB` 控制（默认 32MB，与后端 `core/contracts.py` 对齐）。

## 真实模型接入（PI_PROVIDER=real）

`PI_PROVIDER=real` 时从 `.pi-agent/models.json` 加载模型目录，也支持通过管理后台「AI 设置 → 模型目录」在线维护并热更新。

```bash
mkdir -p .pi-agent && cp models.json.example .pi-agent/models.json
# API Key 可写明文（经后台保存）或 $XXX_API_KEY 环境变量引用
```

- **模型选择**：请求体 `model` 字段来自 `AiModelConfig.model_ref`（格式 `provider/model` 或路由组 `group/<id>`）；未指定时取目录中第一个已配置认证的模型。
- **用户自带模型（BYOK）**：请求体可附带 `model_override` 动态注册临时 provider（按配置哈希隔离，带 SSRF 三层防护与活跃租约），回合结束后不扣平台积分。

## 按模型计费与轨迹上报

- **对话计费**：每轮从 pi 事件流（`message_end`）按 `provider/model` 归集真实 token 用量，成功结束后 POST 到 `{PI_FASTAPI_BASE_URL}/api/ai/service/usage`（带 `x-turn-ticket` 与 `turn_id` 幂等键）；FastAPI 按 `model_ref`（或路由组 `requested_ref`）反查 `AiModelConfig` 结算 Flow Points，失败回合上报 `status="failed"` 不计费。
- **一次性任务计费**：`/v1/task` 不走回调，用量直接附在 `result` 事件由 FastAPI 同步结算。
- **Agent 轨迹**：回合结束时将 L1 无内容结构化事件流上报至 `/api/ai/service/trace`（详见 `docs/ai/ai-trajectory.md`）。

## 模型目录管理台

`.pi-agent/models.json` 是模型目录唯一事实源，管理后台通过 FastAPI 代理调用以下能力：

| 功能 | 端点 | 说明 |
|------|------|------|
| 获取上游模型 | `POST /v1/catalog/remote-models` · `GET /v1/catalog/providers/:key/remote-models` | 拉上游 `/v1/models`，并用 models.dev 补齐 `context_window` / `max_tokens` / `input` |
| 保存服务商 | `POST/PUT /v1/catalog/providers`（可附 `models { added, removed, patches }`） | 服务商与模型增删改在同一次 `mutateCatalog` 原子落盘 |
| 补全模型资料 | `POST /v1/catalog/providers/:key/sync-dev` | 从 models.dev 填充空白字段（不覆盖手填值） |
| 测试连通性 | `POST /v1/catalog/providers/:key/probe` | 16-token 最小请求，返回时延或错误 |
| 查余额 | `GET /v1/catalog/providers/:key/balance` | 内置 DeepSeek / Moonshot / OpenRouter / 智谱 / 硅基流动 / 阶跃适配与自定义表达式（60s 缓存） |
| 查套餐用量 | `GET /v1/catalog/providers/:key/plan-usage` | 火山方舟 Coding/Agent Plan、阿里云百炼 / 腾讯云 Token Plan 按窗口查已用百分比（需账号级 AK/SK） |

## 路由组（选型期 failover）

多个目录模型可绑成 `group/<id>`（落在 `models.json` 的 `routing_groups`）：

- **选型期 failover**：回合开始前挑可用成员；失败成员进入 5 分钟冷却，后续回合自动跳过。刻意不做回合中途换上游，避免流式事件重复。
- **会话粘性**：同一会话 30 分钟内固定成员以命中厂商前缀缓存。
- **策略**：`order`（顺序）、`rotate`（轮换）、`usage`（最少使用）。
- **计费与能力**：成员无单独定价时按 `requested_ref`（组引用）结算；多模态取成员交集，上下文窗口取最小值。

## 运行

```bash
cd ai-service
npm install
cp .env.example .env      # 设置 AI_SERVICE_TOKEN，与 backend/.env 一致
npm run dev               # tsx watch 启动，端口 8300
```

验证：

```bash
curl http://127.0.0.1:8300/health
curl -N -X POST http://127.0.0.1:8300/v1/chat \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{"message":"这份简历怎么样？"}'
```

## 版本基线

- Node.js >= 22
- `@earendil-works/pi-coding-agent@0.83.0`、`@earendil-works/pi-ai@0.83.0`（锁定版本）。升级前先检查 `../.claude/skills/dg-piagent/SKILL.md` 的版本协议。

## Docker

`ai-service` 默认随基础设施启动：

```bash
docker compose up -d ai-service
# 修改源码后重建镜像生效：
docker compose up -d --build --no-deps ai-service
```

## 常用命令

| 命令 | 说明 |
|------|------|
| `npm run dev` | 热重载启动（`tsx watch`） |
| `npm run build` | 编译 TypeScript 到 `dist/` |
| `npm start` | 一次性启动（`tsx`） |
| `npm run typecheck` | TypeScript 类型检查 |
| `npm test` | 运行全部单元测试（`node --test`） |
