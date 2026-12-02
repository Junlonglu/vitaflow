# ResumeFlow 简历流

ResumeFlow 是一个面向求职者的智能简历生成与优化平台，提供在线简历编辑、AI 对话式优化、JD 匹配优化、多模板预览、分享，以及 PDF / JSON 导出能力。项目采用前后端分离架构，后端基于 FastAPI，前端基于 Vue 3 + Vite。

**线上体验：[https://vitaflow.vip](https://vitaflow.vip)**

## 主要功能

- 账号注册、邮箱验证码、JWT 登录与个人资料管理
- 简历列表、创建（空白模板 / 行业起手式 / AI 生成 / 文件导入）、复制、版本保存、头像库与公开分享
- 三栏式工作区（侧栏简历与会话 + 表单/AI 对话 + A4 预览），支持模块化编辑、拖拽排序、头像裁剪上传和自动保存
- 信息库（原子信息）：用户级跨简历事实池，支持从简历提取、按分类管理、导入任意简历，以及对话中由 Agent 检索与提案入库
- 12 套简历模板，支持字体、颜色、间距、头像显示等样式配置
- 后端 HTML 预览，浏览器预览、分享页与 PDF 导出共用渲染服务
- AI 统一对话入口：内置 6 个技能（`/诊断` `/JD匹配` `/重写经历` `/润色` `/翻译` `/开场白`），支持多模态识图、联网搜索（可选）与逐条审阅，AI 产出需用户确认后才写入简历
- 用户自带模型（BYOK）与自定义技能：支持多模型配置、推理强度调节、单文件/ZIP/文件夹导入技能包，密钥采用独立 Fernet 口令加密并留存使用审计
- 模型目录管理台与路由组：后台维护上游服务商、拉取模型列表、models.dev 资料补全、探活、查余额/套餐用量与多模型故障转移
- Flow Points 点数、AI 使用记录、兑换码与点数流水
- PDF 导出（默认 Playwright + Chromium，支持 WeasyPrint 兜底；Word 导出已下线，见下文）
- JSON 导出：完整快照（标题、语言、模板与样式配置、简历数据），可再导入回填成一份新简历，不消耗点数
- MinIO / 阿里云 OSS 对象存储，支持代理访问或公开 URL
- 用户反馈、站内公告、操作审计日志、模板管理和管理后台

## 技术栈

- 后端：FastAPI、SQLAlchemy 2.x、Alembic、MySQL 8、Redis 7
- 前端：Vue 3、TypeScript、Vite、Vue Router、Pinia、Tailwind CSS
- PDF 导出：Playwright、Chromium、WeasyPrint
- 存储：MinIO、阿里云 OSS
- AI 服务：Node.js 22 旁路服务，承载 pi-agent 运行时（`ai-service/`，见 `docs/PROJECT-OVERVIEW.md` §7）

## 项目结构

```text
vitaflow/
├── backend/                         # FastAPI 后端（:8000）
│   ├── app/
│   │   ├── api/                     # 认证、简历、AI、信息库、头像库、自带模型、分享、导出及管理端接口
│   │   ├── core/                    # 配置、数据库、Redis、安全/加密、契约上限、启动自检与简历 Schema
│   │   ├── models/                  # SQLAlchemy 数据模型
│   │   ├── schemas/                 # Pydantic 请求与响应结构
│   │   ├── services/                # 核心业务服务
│   │   │   ├── ai/                  # 仅 token_usage.py：Token 计量工具
│   │   │   └── storage/             # MinIO / 阿里云 OSS / 本地统一存储层
│   │   ├── static/                  # 字体及简历预览、打印公共样式
│   │   ├── templates/resume/        # Jinja2 简历模板与模板片段
│   │   └── main.py                  # FastAPI 应用入口
│   ├── alembic/
│   │   └── versions/                # 数据库迁移版本
│   ├── scripts/                     # 运维与轨迹导出脚本（export_traces.py）
│   ├── tests/                       # 后端单元、接口与文档一致性测试（pytest）
│   ├── .env.example                 # 后端环境变量示例
│   ├── alembic.ini                  # Alembic 配置
│   ├── requirements.txt             # Python 运行依赖（已锁定版本）
│   ├── requirements-dev.txt         # Python 测试依赖（pytest）
│   └── README.md                    # 后端开发与部署说明
├── ai-service/                      # Node AI 服务（pi-agent 运行时，:8300）
│   ├── src/                         # server / agent / prompt / skills / tools / billing / catalog / router / trace
│   ├── .env.example                 # AI 服务环境变量示例
│   ├── models.json.example          # 模型目录与路由组示例
│   └── README.md                    # AI 服务说明与运行方式
├── frontend/                        # Vue 3 前端（:5173）
│   ├── src/
│   │   ├── api/                     # Axios 封装、AI 流式客户端及各业务 API
│   │   ├── components/
│   │   │   ├── admin/               # 管理后台组件
│   │   │   ├── ai/                  # 对话面板、思考过程、工具进度与变更确认组件
│   │   │   ├── announcement/        # 公告弹窗与提示组件
│   │   │   ├── common/              # 跨业务通用状态与展示组件
│   │   │   ├── editor/              # 简历编辑器及字段表单
│   │   │   ├── home/                # 首页与落地页组件
│   │   │   ├── layout/              # 公开页布局与工作区外壳（WorkspaceShell / Sidebar）
│   │   │   ├── preview/             # A4、HTML 与 PDF 预览组件
│   │   │   ├── resume/              # 简历列表、创建、导入与分享组件
│   │   │   ├── templates/           # 模板缩略预览（TemplatePreview）
│   │   │   ├── ui/                  # 通用基础 UI 组件
│   │   │   └── workspace/           # 工作区首页、模板中心、全部简历、密钥隐私面板
│   │   ├── composables/             # 可复用组合式函数（useXxx）
│   │   ├── lib/                     # Markdown 渲染、富文本清理与信息库映射
│   │   ├── router/                  # 路由定义与访问守卫
│   │   ├── stores/                  # 用户、简历、编辑器与会话 Pinia 状态
│   │   ├── styles/                  # 全局样式与设计 token（wb-theme.css）
│   │   ├── types/                   # API、用户、简历和对话类型定义
│   │   ├── utils/                   # Diff、分页、预设与本地化工具
│   │   ├── views/                   # 页面级视图
│   │   ├── App.vue                  # 根组件
│   │   └── main.ts                  # 前端应用入口
│   ├── .env.example                 # 前端环境变量示例
│   ├── package.json                 # 前端依赖与脚本
│   ├── vite.config.ts               # Vite 配置
│   └── README.md                    # 前端开发说明
├── docs/                            # 架构、AI 专题、设计规范与决策记录（索引见 docs/README.md）
├── scripts/audit/                   # 前端视觉与交互回归脚本（npm run audit:ui）
├── .env.example                     # Docker Compose 根目录环境变量示例
├── docker-compose.yml               # 开发态 / 全栈态编排配置
├── AGENTS.md                        # 代码代理与协作约束
├── CONTEXT.md                       # 项目领域术语表
├── LICENSE                          # PolyForm Noncommercial 许可证
└── README.md                        # 项目总览
```

## 文档导航

`docs/` 下按主题分目录，完整索引见 [`docs/README.md`](docs/README.md)。常看的几篇：

| 我想了解 | 文档 |
| --- | --- |
| 架构总览、模块职责、API 与数据模型 | [`docs/PROJECT-OVERVIEW.md`](docs/PROJECT-OVERVIEW.md) |
| 本地 / 全栈启动与启动故障排查 | [`docs/本地开发环境启动指南.md`](docs/本地开发环境启动指南.md) |
| 前端设计规范（颜色、字号、圆角、组件） | [`docs/design-system.md`](docs/design-system.md) |
| AI 子系统的提示词、技能与工具 | [`docs/ai/resume-agent.md`](docs/ai/resume-agent.md) |
| AI 对话端到端链路 | [`docs/ai/ai-call-flows.md`](docs/ai/ai-call-flows.md) |
| 简历 JSON 结构与字段表 | [`docs/data/resume-schema.md`](docs/data/resume-schema.md) |
| 为什么这样设计（关键技术取舍） | [`docs/PROJECT-OVERVIEW.md`](docs/PROJECT-OVERVIEW.md) §14 |

> `docs/learning/` 仅保留两篇 pi-agent 时代的复盘笔记（06、07），供原理参考，不代表当前完整实现；现状一律以 `docs/PROJECT-OVERVIEW.md` 为准。

## 环境要求

- Python 3.11+
- Node.js 22+（`ai-service` 与前端构建均基于 Node 22）
- MySQL 8+
- Redis 7+
- MinIO 或阿里云 OSS，头像、公告图片、AI 对话图片等上传能力需要对象存储
- Chromium 或 Playwright 浏览器，PDF 导出需要

## 快速开始

### 0. 一键 Docker 部署（全栈，可选）

需要 Docker Desktop / Docker Engine，在仓库根目录执行：

```bash
docker compose --profile full up -d --build
```

首次构建会下载 Chromium、中文字体与 OCR 依赖，约 10–20 分钟。启动后：

- 前端：<http://localhost:8080>
- 后端接口文档：<http://localhost:8000/docs>
- MinIO 控制台：<http://localhost:9001>

默认的 `docker compose up -d` 只启动 MySQL / Redis / MinIO / AI 服务，前后端继续按下面的步骤在宿主机运行，适合日常开发（保留热更新）。两种模式的完整说明见 [docs/本地开发环境启动指南.md](docs/本地开发环境启动指南.md)。

> 构建默认走阿里云 Debian / PyPI 镜像；海外部署可在根目录 `.env` 设置 `APT_MIRROR` 与 `PIP_INDEX_URL` 为官方源。

### 1. 创建数据库

```sql
CREATE DATABASE vitaflow DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. 启动后端

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt      # 需要跑 pytest 时改用 requirements-dev.txt
cp .env.example .env
```

根据本地环境修改 `backend/.env`。至少需要配置 MySQL、Redis 和 `JWT_SECRET_KEY`；使用 AI、邮箱验证码、对象存储或导出时，还需要填写对应服务配置。

完成配置后执行数据库迁移并启动服务：

```bash
alembic upgrade head
python -m playwright install chromium
uvicorn app.main:app --reload
```

后端默认运行在 `http://127.0.0.1:8000`，所有业务接口默认以 `/api` 开头。启动后可访问 `http://127.0.0.1:8000/docs` 查看 OpenAPI 接口文档。

如果是 Linux 服务器，建议参考 [backend/README.md](backend/README.md) 安装 WeasyPrint 兜底依赖和中文字体。生产环境也可以配置 `PDF_CHROMIUM_EXECUTABLE_PATH` 指向系统 Chromium。

### 3. 启动前端

```bash
cd frontend
npm install
cp .env.example .env
```

确认 `frontend/.env` 中的 `VITE_API_BASE_URL` 指向已启动的后端 API，然后运行：

```bash
npm run dev
```

前端默认运行在 `http://localhost:5173`，示例配置中的后端地址为 `http://127.0.0.1:8000/api`。

其他脚本：`npm run build` 构建到 `frontend/dist`，`npm run preview` 本地预览构建产物。生产环境可由 Nginx 托管 dist 并将 `/api` 反向代理到 FastAPI。

## 配置说明

完整配置示例见：

- [.env.example](.env.example)（Docker Compose 根目录配置）
- [backend/.env.example](backend/.env.example)
- [ai-service/.env.example](ai-service/.env.example)
- [frontend/.env.example](frontend/.env.example)

常用配置：

| 配置 | 用途 |
| --- | --- |
| `APP_ENV`、`APP_DEBUG` | 应用环境与调试模式 |
| `CORS_ORIGINS` | 允许访问后端的前端地址 |
| `TRUSTED_PROXY_NETWORKS` | 采信 `X-Forwarded-For` 的反向代理网段，默认回环 + Docker 私网。超范围时一律以 TCP 对端地址为准 |
| `DB_*` | MySQL 连接与连接池配置 |
| `REDIS_URL`、`REDIS_KEY_PREFIX` | Redis 连接、验证码、限频、缓存和并发锁 |
| `JWT_SECRET_KEY`、`JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | 登录令牌签名与过期时间。生产环境必须 ≥32 字节且不能是示例默认值，否则服务拒绝启动 |
| `ADMIN_EMAILS` | 管理员邮箱白名单，多个邮箱用英文逗号分隔 |
| `SMTP_*` | 邮箱验证码和反馈回复邮件 |
| `AI_SERVICE_URL`、`AI_SERVICE_TOKEN` | ai-service 旁路地址与共享调用令牌 |
| `AI_SERVICE_CONTEXT_MESSAGES` | 每轮注入模型的历史消息条数上限（默认 12，硬顶 40） |
| `AI_TURN_TIMEOUT_MS`、`AI_PROXY_READ_TIMEOUT_MS` | AI 回合超时链（需满足 Node ≤ 后端代理 ≤ Nginx，启动自检会校验） |
| `SEARCH_PROVIDER`、`SEARCH_API_KEY` | ai-service 联网搜索开关（`none` / `bocha` / `tavily`），配置后才注册 `web_search` 工具 |
| `BYOK_ENCRYPTION_KEYS`、`BYOK_ALLOW_PRIVATE_NETWORK` | 用户自带 API Key 的加密密钥与内网探测开关 |
| `STORAGE_PROVIDER` | `minio` 或 `aliyun_oss` |
| `STORAGE_PUBLIC_URL_MODE` | `proxy` 或 `public` |
| `EXPORT_DIR`、`UPLOAD_DIR` | 导出文件和上传文件目录 |
| `PDF_BASE_URL` | 只给服务端渲染（PDF 的 Chromium/WeasyPrint）取图片与字体用；浏览器预览与分享页走相对地址，不依赖它 |
| `PDF_RENDERER` | `chromium`、`auto` 或 `weasyprint` |
| `PDF_CHROMIUM_EXECUTABLE_PATH` | 系统 Chromium 可执行文件路径，可留空使用 Playwright 自带浏览器 |
| `VITE_API_BASE_URL` | 前端访问的 API 地址 |

生产环境请关闭 `APP_DEBUG`，使用强随机 `JWT_SECRET_KEY`，并通过环境变量或密钥管理服务注入所有凭据。不要提交 `.env`、用户简历、导出文件、上传文件或日志。

## 对象存储

默认配置使用 MinIO：

```env
STORAGE_PROVIDER=minio
STORAGE_PUBLIC_URL_MODE=proxy
MINIO_ENDPOINT=127.0.0.1:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET=vitaflow
```

切换到阿里云 OSS：

```env
STORAGE_PROVIDER=aliyun_oss
ALIYUN_OSS_ENDPOINT=https://oss-cn-hangzhou.aliyuncs.com
ALIYUN_OSS_ACCESS_KEY_ID=your-access-key-id
ALIYUN_OSS_ACCESS_KEY_SECRET=your-access-key-secret
ALIYUN_OSS_BUCKET=vitaflow
ALIYUN_OSS_PUBLIC_URL=https://vitaflow.oss-cn-hangzhou.aliyuncs.com
```

`STORAGE_PUBLIC_URL_MODE=proxy` 时，上传后返回 `/api/files/{object_name}`，由后端代理读取对象，适合私有 bucket。`public` 模式会直接返回对象存储或 CDN 的公开地址。

## PDF 导出

PDF 导出默认使用 Chromium：

```env
PDF_RENDERER=chromium
PDF_BASE_URL=http://127.0.0.1:8000
```

可选模式：

- `chromium`：严格使用 Chromium，失败时直接报错，便于发现浏览器安装或路径问题
- `auto`：优先 Chromium，失败后回退 WeasyPrint
- `weasyprint`：仅使用 WeasyPrint

PDF 导出记录会写入后端导出记录表，并可在管理后台查看。

## JSON 导出与回填

`POST /api/resumes/{id}/export/json` 返回结构化快照，不落盘、不渲染，秒级返回：

```json
{
  "format": "resumeflow-resume",
  "format_version": 1,
  "schema_version": "1.1",
  "exported_at": "2026-11-16T18:20:46+08:00",
  "resume": {
    "title": "前端开发工程师简历",
    "language": "zh-CN",
    "template_id": "tech",
    "template_config": { "theme_color": "#2563eb", "page_margin_top": 14, "...": "..." },
    "resume_data": { "basics": {}, "summary": {}, "education": [], "...": "..." }
  }
}
```

- **不含** `id` / `user_id` / `share_token` / `create_time`：导入是新建一份简历，带 id 会冲突，带分享 token 等于把凭证写进一个会被转发的文件。
- **回填**：把同一个 `.json` 上传到 `POST /api/resumes/import-file`，后端直接建新简历，不调用大模型、不预检也不消耗积分。`template_id` 已被删除时回落 `tech`，`template_config` 过白名单收敛。
- 管理后台的导出记录里，JSON 行的 `file_type` 为 `json`，`file_path` 为占位值 `inline:json`（没有可下载的服务端文件）。

> **Word 导出已下线**：`POST /api/resumes/{id}/export/word` 返回 `410`，前端也不再提供入口。原因是 `word_export_service` 尚未映射 `template_config`（字体 / 主题色 / 页边距），导出的 docx 与预览、PDF 观感不一致。服务实现保留，恢复方式见该路由的 docstring。

## 管理后台

在 `backend/.env` 中配置管理员邮箱：

```env
ADMIN_EMAILS=admin@example.com
```

多个管理员邮箱使用英文逗号分隔。执行 `alembic upgrade head` 后，白名单用户下次登录会同步为管理员，并可通过前端 `/admin` 进入管理后台。

管理后台包含用户、简历、AI 任务、Flow Points、兑换码、公告、反馈、导出记录、模板和系统设置等模块。

## API 与前端路由

后端主要 API 模块：

- `/api/auth`：注册、登录、验证码、用户资料
- `/api/resumes`：简历 CRUD、版本、预览、分享、导出
- `/api/info-fragments`：信息库（原子信息）CRUD、提取与导入简历
- `/api/avatars`：账号级头像库管理
- `/api/user-ai`：用户自带模型（BYOK）、自定义技能与安全审计
- `/api/templates`、`/api/resume-starters`：模板列表与行业起手式
- `/api/shares`：公开分享页读取（无需登录）
- `/api/ai`：AI 对话（NDJSON 流式）、会话管理、能力查询、任务记录与 Flow Points
- `/api/files`：头像、公告图片、AI 对话图片和文件代理
- `/api/announcements`：站内公告
- `/api/feedback`：用户反馈
- `/api/admin`：管理后台（含模型目录代理与操作审计日志）

前端主要页面（完整路由表含守卫逻辑见 [`docs/PROJECT-OVERVIEW.md`](docs/PROJECT-OVERVIEW.md) §8.1）：

- `/`、`/landing`：首页与营销落地页
- `/login`、`/register`：登录与注册（两个路由共用 `Login.vue`）
- `/workspace`：工作区首页（左侧栏为简历与会话入口，中间为对话）
- `/workspace/:id`：工作区内的简历编辑器与预览
- `/workspace/{templates,resumes,info,settings,help,profile,announcements,ai-records,admin}`：模板中心、全部简历、信息库、模型与技能设置、帮助中心、个人中心、公告历史、Flow Points 与记录、管理后台
- `/templates`、`/share/:token`：访客公开模板页与公开分享页
- 旧链接（`/resumes*`、`/help`、`/profile`、`/announcements`、`/ai-records`、`/admin`）保留重定向到对应的 `/workspace/*`

## 项目说明

受个人能力与实践经验所限，项目中难免存在考虑不周或实现不完善之处，欢迎反馈、指正与交流。

## 许可证

本项目采用 [PolyForm Noncommercial License 1.0.0](LICENSE)：

- 允许个人学习、研究、修改和非商业分发。
- 未经授权，不得将本项目用于商业目的。
- 如需商业使用，请联系项目维护者获取商业许可。
