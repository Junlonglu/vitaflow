# docs 文档索引

本仓库文档的唯一入口。**先读 [`PROJECT-OVERVIEW.md`](./PROJECT-OVERVIEW.md)**——它是架构与功能的单一事实源，其余文档都是它的展开或专题补充。

## 按场景找文档

| 我要做什么 | 读这篇 |
| --- | --- |
| 第一次接触项目，搞清有哪些模块、怎么跑起来的 | [`PROJECT-OVERVIEW.md`](./PROJECT-OVERVIEW.md) |
| 把项目跑起来（本地开发 / 全栈 Docker） | [`本地开发环境启动指南.md`](./本地开发环境启动指南.md) |
| 改前端 UI、定样式或组件规范 | [`design-system.md`](./design-system.md) |
| 想把界面改成 WorkBuddy 那种观感 | [`design/workbuddy-visual-reference.md`](./design/workbuddy-visual-reference.md) |
| 改 AI 对话链路、提示词、技能或工具 | [`ai/resume-agent.md`](./ai/resume-agent.md) → [`ai/ai-call-flows.md`](./ai/ai-call-flows.md) |
| 排查「AI 改简历为什么没生效 / 待确认变更怎么走」 | [`ai/ai-chat-pending-change.md`](./ai/ai-chat-pending-change.md) |
| 改简历 JSON 结构、加字段或加模块 | [`data/resume-schema.md`](./data/resume-schema.md) |
| 想知道「为什么当初不用另一种方案」 | [`architecture/pi-agent重构设计.md`](./architecture/pi-agent重构设计.md) 与 `PROJECT-OVERVIEW.md` §14 |
| 要给 Agent 加轨迹记录 / 做 RSI 前置规划 | [`ai/ai-trajectory.md`](./ai/ai-trajectory.md) |
| 要拿轨迹做改进、设计评测集 / 判断某个改动值不值得做 | [`ai/rsi-plan.md`](./ai/rsi-plan.md) |

## 全部文档

### 根目录：入口级（3 篇）

| 文档 | 内容 |
| --- | --- |
| [`PROJECT-OVERVIEW.md`](./PROJECT-OVERVIEW.md) | 架构总览：技术栈、运行时拓扑、仓库结构、后端分层与 API 总表、数据模型、AI 子系统（§7）、前端架构、预览导出、开发约束、技术债、术语表、关键决策（§14） |
| [`design-system.md`](./design-system.md) | 设计规范：颜色、字号、圆角、间距、z-index、表单与展示组件约定，以及 WorkBuddy 对齐层（§6）的落点与写法 |
| [`本地开发环境启动指南.md`](./本地开发环境启动指南.md) | 两种运行模式的环境准备与启动步骤、AI 服务与令牌配置、对话内技能、多模态输入、常见启动故障排查 |

### `ai/`：AI 子系统专题（5 篇）

| 文档 | 内容 |
| --- | --- |
| [`ai/resume-agent.md`](./ai/resume-agent.md) | 提示词三层分层、内置技能、工具契约、交互与确认卡、如何新增一个技能 |
| [`ai/ai-call-flows.md`](./ai/ai-call-flows.md) | 端到端链路：一次对话从浏览器到 ai-service 再落库的完整路径、目录与定价层、一次性任务、BYOK 链路 |
| [`ai/ai-chat-pending-change.md`](./ai/ai-chat-pending-change.md) | `ai-call-flows` 的深入篇：待确认变更（pending-change）的数据流、校验流水线、落库与确认时机 |
| [`ai/ai-trajectory.md`](./ai/ai-trajectory.md) | Agent 轨迹落盘格式：存了什么、缺什么，P0 已落地，P1/P2 待定 |
| [`ai/rsi-plan.md`](./ai/rsi-plan.md) | RSI 规划：论文的七阶段框架、用 7 条真实轨迹核对出的三处硬伤（含两处对现状的纠错）、七阶段落点表、首个实验与评估纪律 |

> `ai-call-flows.md` 与 `ai-chat-pending-change.md` **不标行号**：定位一律用符号名（函数 / 路由 / 端点）。这两篇旧版共标了 80 余处行号，2026-12 核对时七成以上已漂移到无关代码，故整体移除。

### `architecture/`：架构决策（1 篇）

| 文档 | 内容 |
| --- | --- |
| [`architecture/pi-agent重构设计.md`](./architecture/pi-agent重构设计.md) | pi-agent 重构的动机、目标架构、迁移路径。`status: accepted`。**注意它是 2026-09 的设计稿**：§2「目标架构」与末尾「删除范围」描述的是当时的前后状态，被删文件确已删除，读现状请以 `PROJECT-OVERVIEW.md` 为准 |

> 5 个 ADR（Node 旁路服务、统一对话入口、MySQL 事实源、section 级工具、模型目录归属）已合并进 `PROJECT-OVERVIEW.md` §14「关键架构决策」，包含各自被拒方案与理由。

### `design/`：外部设计参考（1 篇）

| 文档 | 内容 |
| --- | --- |
| [`design/workbuddy-visual-reference.md`](./design/workbuddy-visual-reference.md) | WorkBuddy 桌面端界面拆解（v2）：四层 token 架构（含 VS Code 基色桥）、窗口层配置、色板与字体、尺度与动效、布局夹紧常量、骨架屏、页面骨架、组件配方、交互逻辑、技术栈，以及在本仓库落地的四步路径与风险。**拆的是外部某个具体构建**，随外部版本失效，本仓库只用到 token 与组件配方那部分 |

### `data/`：数据契约（1 篇）

| 文档 | 内容 |
| --- | --- |
| [`data/resume-schema.md`](./data/resume-schema.md) | 简历 JSON 契约、字段表、原子信息（信息库）模型。**字段变更时同步改这里和 `backend/app/core/resume_schema.py`** |

### `learning/`：学习笔记（2 篇，非现状依据）

面试向与技术复盘笔记，**不是当前实现的说明**：

- `06-Agent工具调用容错设计.md`：工具调用在「决策 → 校验 → 执行 → 确认 → 恢复」五阶段的容错设计，对照本项目工具链。
- `07-pi-agent-SDK-Prompt分层与Context管线.md`：pi-agent 的 Prompt 资源注入、斜杠命令、Context 到模型请求体的转换链。

> 写于 LangChain 时代的 5 篇（01–05）已于 2026-12 删除：它们分析的 `chains.py`、`graphs.py`、`llm.py`、`prompts.py` 早已从仓库移除，内容无法核对；其中「旧链路为什么 30~50s」的实测结论已转写进 `architecture/pi-agent重构设计.md` §1。

## 维护约定

- **单一事实源**：架构与功能现状只写在 `PROJECT-OVERVIEW.md`；子系统细节写各自专题文档并在总览里留一句指引，不要在总览里复制细节。
- **新增文档**：放到对应主题目录，并**回来更新本索引**——没有进索引的文档等于不存在。
- **失效即改**：重命名或移动文档时，用 `grep -rn "<旧文件名>" --include="*.md" .` 找出全部引用一并修正。
- **不写行号**：文档里引用代码用符号名（函数 / 类 / 端点）加文件名。行号三个月就会漂到无关代码，纠正成本远高于当初省下的那点书写量。
- **规范只写现状**：`design-system.md` 只保留当前规则，不记「某一轮改了多少处」。历史流水账既没人复读，又会把规则淹掉；要留证据就把结论写进正文，过程留给提交信息。
- **数字有断言兜底**：模块数、迁移 head、模板数、工具白名单、提示词章节、简历字段表、z-index 档位与索引完整性，都由 `backend/tests/test_doc_consistency.py` 与代码比对；改任一侧都会红。行数、测试文件数这类每次都变的量**不进文档**。
- **过期就删**：文档的价值是「照着能做对」。指向已删代码、完成即失效的过程记录（审查报告、验收清单、一次性清单）不应长期占位——需要追溯时用 `git log`，不要靠仓库里的死文档。
