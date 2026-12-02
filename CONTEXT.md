# ResumeFlow

智能简历生成与优化平台。本文档定义仓库内的统一领域术语，避免文档、代码与讨论中混用同义词。

## Language

**模型目录（Model Catalog）**:
AI 服务侧提供的可用模型集合（`ai-service/.pi-agent/models.json`）。唯一记录「有哪些模型、模型能力、API Key」的地方。
_Avoid_: 模型列表配置、模型池

**模型策略（Model Policy）**:
管理后台的每条模型配置（`ai_model_configs`）：从模型目录中选定一个模型，并挂上费率、上下文条数、是否上架等业务设置。计费与开关的事实源。
_Avoid_: 模型配置四件套、直连配置

**模型引用（Model Ref）**:
指向模型目录中某个模型或路由组的标识，格式 `provider/模型id`（如 `deepseek/deepseek-chat`）或 `group/<id>`。后端每轮对话凭它路由模型，也凭它归集计费。
_Avoid_: pi_model_ref（旧列名，已废弃）、模型 ID

**faux 模式（Faux Mode）**:
AI 服务用内置假模型运行的模式：不联网、零成本、回复确定性文案，用于开发调试与回归验证。与之相对的是 real 模式（真 Key 调真模型）。
_Avoid_: 假数据模式、mock 模式

**简历对话（Resume Chat）**:
AI 交互的统一入口。所有 AI 能力（诊断、JD 匹配、重写经历、润色、翻译、开场白等）都通过对话完成，不再有独立的功能按钮/API。
_Avoid_: AI 助手功能、聊天功能

**内置技能 / 快捷指令（Resume Skill / Quick Command）**:
对话内的斜杠技能（`/诊断` `/JD匹配` `/重写经历` `/润色` `/翻译` `/开场白`，定义在 `ai-service/src/skills.ts`）。点技能卡或输入 `/名称` 时由 `extractSkillCommand()` 在服务端按需注入本轮系统提示词；自然语言触发时由模型调用 `use_skill` 工具加载（不再使用 pi-agent 的 `PromptTemplate` 展开）。
_Avoid_: 快捷方式、按钮功能

**AI 服务（AI Service）**:
承载 pi-agent 运行时的 Node.js 旁路服务（`ai-service/`）。FastAPI 通过 HTTP/NDJSON 调用它；认证、数据库、计费仍归 FastAPI。
_Avoid_: AI 模块、Agent 服务

**待确认变更（Pending Change）**:
Agent 提出的简历修改提案，处于用户尚未确认的状态。用户点「应用」后才写入简历。
_Avoid_: 修改方案（仅指提案内容本身时可用）

**原子信息（Info Fragment）**:
信息库里的一条事实（一段实习、一个项目、一个奖项、一类技能…）。属于用户而不是某一份简历，可被检索、编辑，并导入任意简历对应模块。分类由 `kind` 决定其落点与字段。
_Avoid_: 简历片段、素材、条目库

**信息库（Info Library）**:
用户全部原子信息的集合，工作区左侧栏入口（`/workspace/info`）。与简历的关系是「事实 → 文档」：先攒事实，再按目标岗位组合。
_Avoid_: 素材库、简历库（那是指简历列表）

**简历 JSON 契约（Resume Schema）**:
`core/resume_schema.py` 声明的模块与字段表，是前端表单、AI 工具、信息库导入与导出渲染的共同契约；`schema_version` 随字段表递增，写入前统一经过 `normalize_resume_document`。
_Avoid_: 简历模板（那是指视觉模板）、简历格式说明

**增量修改（Incremental Update）**:
Agent 通过 `update_resume` 工具只提交被修改的模块或条目，而非重发整份简历数据。
_Avoid_: 局部更新、diff 修改

**四层防御（Four-Layer Guard）**:
保证未要求修改的内容不被改坏的机制组合：Prompt 约束、后端加载真实快照、按 id 分级合并、数值防幻觉校验 + diff + 人审。
_Avoid_: 校验层、安全层

**Flow Points**:
用户消耗平台 AI 服务的点数货币，按模型粒度计费（每次调用 + 百万 token 单价）；BYOK 回合不消耗平台点数。

## Retired

**简历评分（Score Resume）**:
已移除的功能（单次调用约 51s，独立价值低）。

**pi_model_ref**:
模型引用的旧列名，已更名为「模型引用（model_ref）」。「pi」字样源于 pi-agent SDK 的内部叫法，字段名不应绑定具体实现。
