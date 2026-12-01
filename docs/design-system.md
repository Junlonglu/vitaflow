# ResumeFlow 设计系统

> 定位：规范化文档。描述项目当前 UI 的事实基线，并对不一致处给出**目标态规则**；发现的存量偏差统一收敛到文末「存量改造项」，不在本文档交付时修改代码。
>
> 受众：AI 结对协作（规则速查置顶）+ 前端开发者参考。

---

## 0. AI 协作速查

改前端时逐条遵守；与正文冲突以正文为准。

1. **只用 Tailwind 原子类**，不写自定义 CSS/SCSS（全局例外仅 `src/styles/index.css`）。
2. **灰阶只用 `zinc-*`**，禁止 `gray-*`/`slate-*`（存量 gray 见文末清单，遇到即改）。
3. **主操作色是黑（`zinc-900`）**，不是蓝色；`blue-600` 只用于链接、强调、信息提示、选中焦点。
4. 新 UI 组件先找 `src/components/ui/`，没有再用 shadcn-vue 生成后改造，禁止直接在业务组件里手写完整弹窗/下拉等复杂控件。
5. 弹窗一律遵循 ConfirmDialog 结构模式（Teleport + 遮罩 `bg-wb-scrim/40 backdrop-blur-sm` + `rounded-2xl shadow-wb-dialog` + 底部灰底按钮区；遮罩别再写 `bg-zinc-950/*`，暗色下会变白雾；入场用 `wb-anim-scrim` + `wb-anim-panel`，别让遮罩跟着面板一起位移）。
6. 图标只用 `lucide-vue-next`，默认尺寸 `h-4 w-4`。
7. 轻提示用 `showGlobalToast()`（`src/utils/toast.ts`），不要自造 toast。
8. **主题用 `<html data-theme="light|dark">` 单开关**：`dark:` 变体已接到这个开关，不要再写 `prefers-color-scheme` 媒体查询或 `.dark` 类；颜色走 `zinc-*` / `bg-wb-scrim/*` 语义变量，别写字面量。
9. 语义色：成功 `emerald-600`、危险 `red-600`、警告 `amber-500`，不要换其他色相。
10. 全局样式/浏览器兜底只能加在 `src/styles/index.css`，且需注释说明原因。
11. **扁平优先**：静态内容不叠「边框 + 阴影 + 底色」三件套；选中/聚焦只给一处信号（浅灰底 `bg-zinc-100` 或描边），阴影只留给浮层（下拉、弹窗、抽屉）。
12. **不用胶囊**：`rounded-full` 仅限头像、圆形图标按钮、圆点；分段控件、筛选标签、状态标记一律 `rounded-md`，选中态用 `bg-zinc-100`/`bg-zinc-200/70`，不用「黑底胶囊 + 内嵌白块 + 阴影」。圆角大小按 §1 圆角阶梯递进（行 6 / 控件 8 / 容器 12 / 大容器与弹窗 16），**不要把所有圆角统一压到 `rounded-md`**。
13. 图标默认单色（`text-zinc-400`，选中 `text-zinc-500`），不做彩色图标底块与 hover 上浮动画；**侧栏常驻图标例外**，统一 `text-zinc-600`（§3.4.1）。
14. **预览类卡片只留一圈框**：缩略图（简历预览、模板预览）一律贴边由卡片自身的 `ring`/`border` 当唯一边框，预览组件用 `bare` 模式去掉自己的 `border`+`rounded`，底部用渐变过渡到白，不要再套「外层边框 + 内层描边 + 页面白底」三层，否则会出现明显的框中框。
15. **弹窗交互由外壳负责**：所有基于 `AppDialog` 的弹窗自动获得 Esc 关闭、body 滚动锁（引用计数）、焦点进出、`role="dialog"`/`aria-modal`；业务侧不要再自己绑 keydown 或改 `body.style.overflow`。纯图标按钮必须有 `aria-label`（巡检脚本会把无名按钮计为缺陷）。
16. **设置类页面**：内容列 `max-w-3xl` 居中，白卡各占一块（`rounded-xl border-zinc-200 p-5 sm:p-6`），标题行右放状态/操作，说明文字独占一行，底部仅一行浅灰边界说明；密集表单可降到 `h-9 + rounded-lg + text-[13px]`，但同一页面内高度必须一致。涉及密钥/隐私等敏感能力时，最后一张卡必须如实写出「存哪里 / 谁能看到 / 如何彻底删除 / 轮换策略」四项（`dt/dd` 两列，不新增彩色卡片），并配一个需二次确认的破坏性操作与「最近使用记录」列表；部署状态用 `rounded-md bg-zinc-100 text-xs` 小标记，异常态才允许 `bg-amber-50`。不要写「绝对安全」「零知识」这类与代理架构不符的承诺。
17. **一对多配置用「列表 + 内联编辑区」，不用弹窗套弹窗**：模型配置、技能这类「可保存多条」的设置，卡片上半部是 `divide-y` 列表行（名称 + 次要信息一行、说明独占一行、右侧开关/编辑/删除图标），下半部是同卡片内展开的浅灰编辑区（`rounded-xl border-zinc-200 bg-zinc-50/40`）。这样 Esc/滚动锁归属简单、移动端不超屏、编辑态与列表能同时对照；只有单条、字段极少的编辑（如技能正文）才用 `AppDialog`。状态标记（`默认`、`推理 深度`、来源）用 `rounded-md bg-zinc-100 text-xs`，不要新增彩色徽章。
18. **触屏可达**：任何 `opacity-0 group-hover:opacity-100` 的真实操作按钮都必须加 `touch-always-visible`（全局样式里用 `@media (hover: none)` 强制常显）；不要用宽度断点代替，因为宽屏平板也可能没有鼠标。纯装饰性的箭头/提示文字不受此约束。
19. **列表/内容页三件套**：加载骨架（与卡片同尺寸同圆角）、空态（区分「库为空」与「筛选无结果」两套文案）、分页（`totalPages > 1` 才出现）缺一不可；卡片网格、分类 chips、悬浮操作的具体类见 §3.6，页面骨架见 §4.4。搜索/筛选请求必须防抖（≥260ms）且把条件真正传给后端，不要只在前端过滤一页数据。
20. **AI 输入区单一来源 `AiComposer.vue`**：`components/ai/AiComposer.vue` 同时承载工作台首页与简历内对话面板，外壳类名仍取自 `composerStyles.ts`。两端差异只能用 props 表达——首页传 `:show-session-actions="false"`（还没有会话，就不该有「新对话 / 清空」），其余（模型选择、图片附件、斜杠技能、Enter/IME 处理、发送键）必须完全一致。任何页面不要再手写「textarea + 发送键」的组合。
21. **侧栏「新建对话」挂在父行，不占列表行**：做成父行右侧的图标按钮（`MessageSquarePlus`，20×20，`hit-area` + `touch-always-visible`），hover 显形；它和时间戳**共用同一格**（`absolute right-2` 叠在时间上，hover 时时间淡出、图标顶上），不要另起一列——另占一格会把父行时间戳右缘挤得与会话行错开（否则对齐断言会红），标题也要白白让出 20px。会话列表末尾那一位只留给「查看更多 / 收起」，不要把新建动作做成列表里的一行（会被折叠挤走，且与默认标题「新对话」同字）。触屏常显时记得给同格文字加 `.touch-hide-meta`，否则两者叠在一起。
22. **tooltip 方向可按元素指定**：默认仍放下方（与 WorkBuddy 一致），但**下方紧贴可点条目、气泡落下去就会盖住邻居**的位置必须写 `data-tooltip-placement="top"`（`utils/tooltip.ts` 读取；那一侧确实塞不下才自动翻边）。侧栏父行右侧的「新建对话 / 展开对话」是一行里的图标、下面紧接会话列表，两个都朝上。tooltip 文案**只写动作名**，不写快捷键——快捷键由 `⌘/Ctrl + Alt + N` 这类全局手势承载，塞进气泡既长又抢注意力，还容易被误读成「必须按这个」。
23. **侧栏导航行不给原生 `title` 气泡**：侧栏是密集列表，原生 tooltip 是系统级浮层（深底、带尖角、约 1s 延迟），弹出必然盖住紧邻的会话行，且样式不受控。父行标题这类「被截断也只是少几个字、点开就是完整标题」的文字，出口用**父行按钮的 `aria-label`**（语义出口）+ 打开后看全文即可，不要再挂 `title`。这条只约束侧栏这类**导航密集区**；卡片式列表（简历库卡片用 `group/title` 自定义气泡）不受影响——那里的自定义气泡是控制样式的，不是原生 `title`。
24. **tooltip 克制：先让设计自己说话**：① 按钮已有可见文字 → 不挂 `title`；② 纯图标按钮且图标在上下文里语义自明（关闭、删除、编辑、置顶、缩放、撤销/重做、拖动手柄、发送）→ 只给 `aria-label`，不弹气泡；③ 说明 / 快捷键 / 操作指引 → 值得常驻的写成标题或控件下方一行灰字，不值得的直接删。tooltip 只留给「图标含义确实不明显」（如侧栏父行「新建对话」、窄屏只剩图标的「版本」）和「用户内容被截断且别处看不到全文」两类。用户侧页面不再新增 `FieldTip`；管理后台的技术数据（模型 ref、错误信息）仍可用 `title` 作全文出口。

---

## 1. 技术栈基线

| 项 | 事实 |
|---|---|
| 框架 | Vue 3 + Vite + TypeScript |
| 样式 | Tailwind CSS **v4**（`@import "tailwindcss"` 于 `src/styles/index.css`），无 SCSS |
| 无头组件 | radix-vue（shadcn-vue 模式，`components.json`：`cssVariables: false`） |
| 图标 | lucide-vue-next（约 45+ 文件使用），个别自绘 SVG（BrandLogo、FlowAgentIcon、FlowPointIcon） |
| 暗色模式 | 支持，`<html data-theme="light\|dark">` 单开关 + 中性阶变量翻转；首屏有防闪脚本，`useTheme` 提供浅色 / 深色 / 跟随三档 |
| 全局样式 | 唯一入口 `src/styles/index.css`（同时 `@import` 了 `wb-theme.css`）：body 背景 `#f7f7f8`（变量）、文字中性近黑、字体栈**逐字对齐 WorkBuddy 系统栈**（见 §2 字体栈）、开启字体平滑；`@theme` 覆盖了 zinc 灰阶（中性化）与 `--font-sans` / `--font-mono`；含 `.thin-scrollbar`、选区基线、富文本重置、旧浏览器 oklch/color-mix 兜底变量 |
| 字体单一来源 | `src/styles/wb-theme.css` 的 `:root` → `--wb-font-sans` / `--wb-font-mono`；`@theme inline` 的 `--font-wb-*`、`index.css` 的 `--font-sans` / `--font-mono` 和 `body` 全部引用它。**不要在第二个文件里再写一份字面量** |
| 注意 | Tailwind v4 **不使用 JS 配置文件**（原 `tailwind.config.js` 已删除）。没有自定义主题扩展，颜色直接用默认色阶（灰阶用 `zinc-*`）；不要在项目根新增 `tailwind.config.js`，v4 不会读取 |

**并列可点击行**：同一列表里相邻行之间必须留 **4px**（容器 `space-y-1`，或行自身 `mb-1`），**不允许行与行直接相接**——两块 `bg-zinc-*` 贴上就成了一条，看起来像「整块被选中」，也会让鼠标划过时分辨不出高亮的是哪一行。树形列表的父子之间单独用 `mt-1.5`（6px）拉开层级。

适用范围：侧栏主导航、简历树、会话行、搜索结果、账号菜单、右键菜单、管理后台二级导航。**改一处就要连带检查同一体系里的其它列表**，不要只修截图里看到的那一段。

**字号阶梯**（6 档清晰刻度，不再随手写 `10/10.5/11/12.5` 碎档）

| 用途 | 类 | px | 字重 / 颜色 |
|---|---|---|---|
| 页面标题 | `text-[20px]`（对话空态 `22px`） | 20–22 | `font-semibold` + `tracking-tight` + `zinc-900` |
| 区块/卡片标题 | `text-[15px]` | 15 | `font-semibold` + `zinc-900` |
| 正文（表单值、表格主值、富文本、对话引导副标题与技能名） | `text-sm` | 14 | 常规 + `zinc-700`（主标题/主值 `zinc-900`） |
| 导航与紧凑控件（侧栏父行、后台二级导航 / 侧栏子行、说明文字、`Select size="sm"`） | `text-[13.5px]` / `text-[13px]` | 13.5 / 13 | 列表 `zinc-700`（选中 `font-semibold zinc-900`）；说明文字 `zinc-500` |
| 辅助信息（表头、KPI 辅助行与环比、分组标签、徽标、元信息） | `text-xs` | 12 | 表头/卡片标签 `zinc-500`；次要计数/元信息 `zinc-400`，配 `tabular-nums` |
| 侧栏行尾时间戳（唯一紧凑特例） | `text-[11.5px]` | 11.5 | 常规 + `zinc-400`，配 `tabular-nums`（248px 窄侧栏防挤压标题） |

规则：
- **业务 UI 底线 12px（`text-xs`）**，禁止 `text-[10px]` / `text-[10.5px]` / `text-[11px]`，Windows 微软雅黑在 12px 以下发虚。仅两种例外：营销首页 `HeroSection` 的微缩 A4 纸画布插画与 `BrandLogo` 品牌副标；以及 4 处待改的存量（`ResumeCard` 徽标/时间戳、`AiLoading`、`DateTimePicker`，见 §5）。
- **中文的 500 是假的**：字体栈是系统雅黑（对齐 WorkBuddy 后仍是 `Microsoft YaHei`，结论不变），只有 Regular 与 Bold 两档，`font-medium` 不产生视觉差异。要表达「选中/强调」必须用 `font-semibold`（600），并且字重变化只给选中态，不要给 hover（hover 只变底色）。
- 颜色承载层级：`zinc-900` 主 → `zinc-700` 常规 → `zinc-600` 次级 → `zinc-500` 说明 → `zinc-400` 元信息。**需要阅读的正文不许用 `zinc-500` 及更浅**。
- **hover / active 底色只走语义变量**：`hover:bg-wb-hover`（亮 `rgb(0 0 0 / 5%)`、暗 `rgb(255 255 255 / 6%)`）、`active:bg-wb-active`（8% / 10%），定义在 `wb-theme.css` 的 `--wb-bg-hover` / `--wb-bg-active`。**禁止再写 `hover:bg-zinc-50`（含 `/50` `/60` `/70`）**——zinc-50 是 `#fafafa`，在白色纸面上叠完几乎等于白。列表项、表格行、菜单项这类「整块可点」的元素用这一档；已经在 `bg-zinc-100` 容器里的行悬停用 `hover:bg-zinc-200/50` 一档，不要跨。
- 标题 `font-semibold tracking-tight`，`text-[14px]` 与 `text-sm` 等价，新代码优先写 `text-sm`。

**字体栈实测（2026-11-15）**：WorkBuddy 桌面端**不自带中文 Web Font**，用的是系统字体栈。本机 `app.asar.unpacked/renderer/assets/dist-eTnrGI8p.css` 里的声明是

```
-apple-system, BlinkMacSystemFont, "PingFang SC", Helvetica, Arial,
"Microsoft YaHei", "微软雅黑", "黑体", Heiti, sans-serif
```

macOS 落 San Francisco + 苹方；**Windows 用 CDP `CSS.getPlatformFontsForNode` 实测：拉丁/数字 → `Arial`（25 字），中文 → `Microsoft YaHei` 微软雅黑（4 字）**，与「仅 `Arial, "Microsoft YaHei"`」的对照组结果完全一致。

**全站已对齐（2026-11-15）**：字体栈唯一来源是 `wb-theme.css` 的 `:root` → `--wb-font-sans` / `--wb-font-mono`（逐字抄上面这串声明 + WorkBuddy 等宽栈）；`@theme inline` 的 `--font-wb-*`、Tailwind 的 `--font-sans` / `--font-mono` 与 `body` 全部引用它，**不再有第二份字面量**。改后 CDP 复测：33 字探针里 31 字落 `Arial`、2 字落 `Microsoft YaHei`，与「仅 `Arial, "Microsoft YaHei"`」对照组逐字一致；等宽栈落 `Consolas`（中文回落 `NSimSun`）。回归审计每格都会断言这三处同源且不含 `Inter`。

改前 `--font-sans` 以 `Inter` 打头，既没有 `@font-face` 引入、系统也未安装，**这个声明从未生效**——整串（含拉丁与数字）都落 `Microsoft YaHei UI`，与「微软雅黑」是两套字体文件。移除它是修正死声明，不是换一套字体设计。注意 `docs/design/workbuddy-visual-reference.md` 还记了聊天面 `--cr-font-family`（PingFang 打头）与 VS Code 继承的 body 栈：WorkBuddy 各区域确有多套栈，但 Windows 上落字同样是 Arial + 微软雅黑，本项目统一取上面实测的这一串。

**圆角阶梯**（五档，按元素尺寸递进；勿随意新造）

| 类 | 值 | 用途 |
|---|---|---|
| `rounded-full` | 9999px | 仅头像、圆形图标按钮、状态圆点；**不作为分段控件/标签/按钮的形状** |
| `rounded-md` | 6px | 密集列表行（侧栏简历行、会话行、「新对话」）、菜单项、内联小徽标、图标按钮的 hover 底、分段控件容器 |
| `rounded-lg` | 8px | 按钮（`Button.vue` 基础类即此档）、单行输入框、搜索框、附件缩略图、模块导航项、模式切换 tab、移动端底部 tab、缩略图内框 |
| `rounded-xl` | 12px | 卡片（简历卡、模板卡、个人中心/帮助中心/后台的白卡）、消息气泡、所有浮层（下拉面板、右键菜单、确认气泡、斜杠指令菜单）、大虚线空态框 |
| `rounded-2xl` | 16px | 大容器与弹窗：对话输入区（composer）、`AppDialog`、`ConfirmDialog`、导出进度、轻量提示卡、编辑器内的表单卡 |
| `rounded-3xl` | 24px | **仅营销面**：首页 hero 纸面、首页模板展示卡、功能卡（`sm:` 档）。应用内的卡片/弹窗不要用这一档 |

判断口诀：**行 6 / 控件 8 / 容器 12 / 大容器与弹窗 16 / 营销面 24**。看过 WorkBuddy 的实测基线——删除确认气泡圆角 12px、气泡内按钮 8px、侧栏列表行接近直角（4–6px）、对话输入框 16px（大高度容器）、圆角刻度 0/2/4/6/8/12/16/20/24，与上表一致；单调地把所有圆角压到 6px 会让 40px 以上的容器明显发「方」，把列表行提到 12px 又会回到胶囊感。

**不要写任意值圆角**：`rounded-[2rem]`、`rounded-[20px]`、`rounded-[1.25rem]` 这类一律不许（2026-11-14 已把 46 处全量归位到阶梯上，原 32px 全部降到 12/16/24）。缩略图内框比外框低一档：外 12 → 内 8，外 16 → 内 12。

**对话输入区（composer）的结构基线**（对齐 WorkBuddy）：外层 `rounded-2xl border border-zinc-200` + 极轻阴影，聚焦时只把边框提到 `zinc-300` 并加 `ring-2 ring-zinc-900/[0.04]`；底部工具条左起为「`+` 加附件 → 模型名+⌄ 的纯文字 Select（无前置图标）」，右侧为「新对话 / 清空 / 圆形发送（`rounded-full bg-zinc-900`，禁用变 `bg-zinc-200`）」；输入区与工具条之间不留分隔线。

**composer 尺寸基线**（2026-11-24 上调，此前 13px 字 + 单行高度放在这么宽的列里明显偏小）：输入区 `px-4 pt-3.5 text-[14px]`，`sm:` 升到 `px-5 pt-4 text-[15px]`；文本域初始 `min-h-[56px] sm:min-h-[68px]`、上限 `sm:max-h-[200px]`（超出转内部滚动）；工具条 `px-2.5 pb-2.5 pt-1 sm:px-3`；工具条内的图标按钮、ghost Select 与发送键**统一 36px（`h-9`）**，同一行不出现三种高度。文案值都在 `components/ai/composerStyles.ts`，两端只引用、不各写一份。

**宽度由宿主决定，不由 composer 决定**：首页列宽 800px；编辑器对话列 700px 且左右各留一档 padding（`px-4 md:px-6`），与上方消息列表同宽同对齐。

**不透传 attrs 的组件，外部 `class` 会被静默丢弃**（2026-11-24 实际踩到，全仓逐个修正 14 个）。两类中招：
1. **多根模板**（如 `form` + `ConfirmDialog`）——Vue 不知道该合并到哪个根，直接丢弃；
2. **根只有 `<Teleport>`**（各类弹窗）——attrs 停传送门上，到不了可见面板。

表现都一样：不报错、不警告，只是**样式没生效**（输入框撑满父容器、贴死两边；传 `class="mt-5"` 毫无反应）。修法：组件内 `defineOptions({ inheritAttrs: false })` + 在语义根（面板层，不是遮罩）上 `v-bind="$attrs"`；有 `v-if`/`v-else` 多分支的要**逐分支绑定**。给组件传 `class`/`style`/`id` 前，先确认它有没有 `inheritAttrs: false`。


另：`w-[calc(100%-2rem)]` 这种减号不带空格的写法**是有效的**——Tailwind 编译（Lightning CSS）会把任意值规范化成 `calc(100% - 2rem)`。排查宽度异常时不要往这上面归因，先看元素上的 `className` 里到底有没有那条类。写法上仍推荐 `w-[calc(100%_-_2rem)]`（下划线代替空格），成文即合法，不依赖构建链的隐式修补。

**Button 的圆角覆盖坑**：`Button.vue` 基础类已含 `rounded-lg`，调用处**不要再写 `rounded-md`**（Tailwind 同组工具类按尺度排序，基础类会盖掉它，代码与实际渲染不一致）。需要更圆时写 `rounded-xl`（大于基础档才生效），需要更方时只能改基础类。

**阴影阶梯**：默认**无阴影**（静态卡片用 `ring-1 ring-zinc-200/70` 或 `border-zinc-200` 表达边界）；浮层一律用 `shadow-wb-popup`（下拉、弹窗、抽屉、toast），不再出现 `shadow-xl` / `shadow-2xl`。聚焦态用 `ring-1 ring-zinc-300`、`focus-within:ring-2 ring-zinc-900/[0.04]` 表达，不用彩色 glow。编辑器画布内允许自绘 rgba 阴影，业务页面不允许。

**z-index 约定**：全站只有 **9 档命名 token**，定义在 `styles/wb-theme.css` 的 `@utility z-*`。新浮层先在这张表里找档位，**不要就地写 `z-[数字]`**。

| 档 | 类 | 值 | 用途 |
|---|---|---|---|
| 内容抬升 | `z-base` | 10 | 渐变遮罩、图片上的操作条、卡片内浮层 |
| 组件上层 | `z-raised` | 20 | 面板头、装饰浮层、表单行 hover 时抬升 |
| 吸顶 | `z-sticky` | 30 | sticky 导航、编辑器工具条、拖拽分隔条、移动端底栏 |
| 遮罩 | `z-scrim` | 35 | 抽屉/菜单的全屏点击遮罩 |
| 抽屉 | `z-drawer` | 40 | 抽屉与侧面板（编辑器样式/模板面板） |
| 弹窗 | `z-modal` | 50 | `AppDialog`、ConfirmDialog、全屏预览 |
| 次级层 | `z-overlay` | 60 | 叠在弹窗之上：`ConfirmPopover`、日期层、二级弹窗 |
| 浮层 | `z-popover` | 70 | Select content、侧栏右键菜单 |
| 提示气泡 | `z-tip` | 75 | 全站 tooltip：必须高于弹窗与下拉，低于 toast |
| 提示 | `z-toast` | 80 | `toast.ts`，永远最上 |

排序口诀：**内容 < 吸顶 < 遮罩 < 抽屉 < 弹窗 < 次级层 < 浮层 < 提示气泡 < 提示**。`z-popover` 必须高于 `z-modal`——Select 的展开面板要能盖住它所在的弹窗；tooltip 再高一层，但**不能盖过 toast**。

---

## 2. 设计 Token（语义 → Tailwind 类映射）

> 本项目不定义自定义 token 变量，语义靠「映射表 + 使用规则」约束；映射对象是 Tailwind 默认色阶。

### 2.1 色彩

| 语义 | Tailwind 类 | 色值 | 使用场景 |
|---|---|---|---|
| 主操作色（近黑） | `bg-wb-primary` / hover `bg-wb-primary-hover` | 日 #000000e6 / 暗 #ffffffeb | 主按钮（见 §6）；管理后台选中态、toast 底、深色徽标仍用 `bg-zinc-900` |
| 强调色（蓝） | `text-blue-600` / `bg-blue-50` 等 | #2563eb | 链接、进度/信息图标、编辑器标题聚焦态、蓝底浅色提示区 |
| 成功 | `text-emerald-600` / 底 `emerald-50`、toast 图标 `emerald-400` | #059669 | 保存成功、成功 toast |
| 危险 | `bg-red-600` / hover `bg-red-700`、文字 `text-red-600`、底 `red-50` | #dc2626 | danger 按钮、删除确认、错误文案 |
| 警告 | `text-amber-500` | #f59e0b | 保存中状态、琥珀色提示（「未选择」等） |

**规则**：
- 主按钮 = `<Button>` 默认档（`bg-wb-primary text-white hover:bg-wb-primary-hover`，100ms、按下缩 .97）；内联写法用同一组值。蓝色不是主操作色，禁止把主按钮改成蓝底。
- **填色与文字必须成对**：`bg-wb-primary` 上的字用 `text-white`（暗色下 white 代表纸面色，会自动变深）；`bg-red-600` / `bg-blue-500` 这类**饱和强调填充**上的字用 `text-wb-on-solid`（两种主题都是白色）。压在照片/遮罩上的字用字面白 `text-[#fff]`，不要用 `text-white`。
- **不要用 class 覆盖 Button 的观感**：给 `<Button>` 传 `class` 只写尺寸、圆角、间距、宽度（`h-11`、`rounded-xl`、`px-8`、`w-full`）。颜色、阴影、`transition-*`、`active:scale-*` 一律由组件决定——写上去会盖掉组件默认值，历史上有 27 处这样退回了旧观感。
- 语义色只允许上表色值；需要浅底时用对应 `-50` 色。
- 唯一扩展：能力/标签类徽标允许 `purple`（`bg-purple-50 border-purple-200/60 text-purple-700`，如「多模态」标签）；purple 不得用于按钮、文字正文或状态反馈。
- 灰阶一律 `zinc`。`gray-*` 是存量偏差，新代码禁止。

### 2.2 背景分层

| 层 | 类 | 说明 |
|---|---|---|
| 页面底 | body `var(--wb-page-bg)`：日 `#f7f7f8` / 暗 `#0b0b0d`；局部 `bg-zinc-50/30~50` | 浅灰底 |
| 纸面 | `bg-white`：日 `#ffffff` / 暗 `#17171b` | 卡片、弹窗面板、输入框底色 |
| 卡片 | `bg-white border border-zinc-200`（或 `ring-1 ring-zinc-200/70`），**无阴影** | 内容承载单元 |
| 嵌入区 | `bg-zinc-50/50` ~ `bg-zinc-100/80` | 卡片内的次级分区 |
| 毛玻璃页头 | `bg-white/80 backdrop-blur-md` | 用户端/编辑器顶栏 |
| 遮罩 | `bg-wb-scrim/40 backdrop-blur-sm` | 弹窗背景。**不要用 `bg-zinc-950/40`**——它会随主题翻成白色雾 |
| 吸顶条 | 必须带 `border-b border-zinc-200/60`（或 `ring-b`），滚动时内容从它下面穿过要有明确分界 | 不靠阴影区分——静态内容一律无阴影 |

**阴影只属于浮层，且分 8 档**：`card` / `card-soft` / `card-hover` / `dropdown` / `dialog` / `dialog-md` / `drawer` / `elevated`，另保留 `popup` 作存量兜底。按「离用户多近」选档，不按大小；同一个组件换位置不换档。静态内容（列表行、输入框、开关滑块）仍然一律无阴影。

### 2.3 文字分级

| 层级 | 类 | 用途 |
|---|---|---|
| 标题 | `text-zinc-900`（ ConfirmDialog 标题用 zinc-900）+ `font-semibold` | 卡片/弹窗标题 |
| 正文 | `text-zinc-700` ~ `text-zinc-800` | 表单值、列表内容 |
| 次要 | `text-zinc-600` | 说明、导航未选中 |
| 辅助/占位 | `text-zinc-500` / `text-zinc-400` | 描述文字、placeholder、禁用图标 |

**截断与出口**：用 `truncate` / `line-clamp-N` 就默认它可能会裁掉内容，此时必须同时给出完整文本出口——自定义 hover 气泡优先，其次 `title`，**两者不并用**（会弹两个）；导航密集区（侧栏会话行、父行）用 `aria-label` 作语义出口即可，不弹视觉气泡。中文标签不要靠换行规避截断，断行点几乎必然落在词中间。

### 2.4 边框

- 统一 `border-zinc-200`，页面顶栏等轻分隔用透明度变体 `border-zinc-200/60 ~ /80`。
- 卡片内分隔线 `border-zinc-100`。
- 聚焦（鼠标/程序化）：输入框 `focus:border-zinc-500`；Select 打开态 `border-zinc-900 ring-1 ring-zinc-900`；其余输入类控件统一 `focus:border-zinc-900`，**不再使用蓝色聚焦环**（2026-11-14 已收口）。
- 聚焦（键盘）：全站一条全局规则——`:is(a, button, [role=button], [role=tab], [role=checkbox], [role=radio], [role=option], [role=menuitem], [role=switch], summary, [tabindex]:not([tabindex="-1"])):focus-visible` 画 `2px solid var(--wb-focus-ring)`、`outline-offset: 2px`。只在 `:focus-visible`（键盘 Tab / 读屏）出现，鼠标点击不出现；**输入类控件排除在外**，它们靠边框加深表达焦点，再叠外描边会出现双边框。写新组件时只要用 `<button>` 或语义 `role`，焦点环自动生效，不需要自己写 `focus:ring-*`。

### 2.5 间距与密度

间距不用「看着差不多」，只用 **4 的倍数**：`4 / 8 / 12 / 16 / 20 / 24 / 32 / 40 / 48`。半档只允许 `2px` 用于图标与文字的贴合间距（`gap-0.5`）。

| 值 | 类 | 典型用途 |
|---|---|---|
| 4 | `gap-1` / `space-y-1` / `mb-1` | 相邻可点行之间、图标与徽标 |
| 8 | `gap-2` / `p-2` / `px-2` | 行底色距容器边缘、图标与文字、页边距（窄容器） |
| 12 | `px-3` / `gap-3` | 行内文字距底色边缘、卡片内边距（小） |
| 16 | `p-4` / `space-y-4` | 卡片内边距、表单纵向间距 |
| 20 | `px-5` / `pl-5` | **侧栏内容轨**（图标/标题左缘）、段落间距 |
| 24 | `p-6` / `space-y-6` | 页面区块间距、大卡片内边距 |
| 32 / 40 | `px-8` / `pl-10` | 页面左右留白、其它二级缩进（侧栏会话行现为 `pl-8` = 32） |

**侧栏内容轨（20 / 40，只有两条）**——这是「看起来松不松」的主因，比行高更敏感：

| 部位 | 位置 | 算法 |
|---|---|---|
| 行底色块 | 距面板左边 8 | 容器 `px-2` |
| 一级轨（导航图标、**分组标题文字**、简历条目图标） | 距面板左边 20 | 8（容器）+ 12（行内 `px-3`），或标题行直接 `px-5` |
| 二级轨（简历条目标题、会话行文字、骨架、「查看更多 / 新对话」文字、搜索结果条目标题） | 距面板左边 40 | 有图标的行：20 + 图标 14 + `gap-1.5` 6；无图标的会话行 / 查看更多：`pl-8`（32 + 容器 8）；「新对话」`pl-3` + `Plus`(14) + 6（搜索框文字 42 属同一带） |

**没有三级轨**：曾把会话行让到 48 轨制造「20 → 40 → 48 单调递增」，但对照 WorkBuddy 截图后撤回——它的父项文字与所有对话文字同轨，层级靠「分组标题独占一行 + 图标只属于条目 + 选中加粗」表达，不靠逐级缩进。右移一档还会让长标题更早截断。

判定口诀：**底色比文字轨多让 12px（左右各一）；全站侧栏只有 20 / 40 两条文字轨**——分组标题与所有常驻图标在 20，父行、会话行、查看更多、新对话的文字全在 40，上下对齐成一条竖线；「父级」由图标承担，不是靠把标题推到二级轨（改前正是这样，造成层级倒挂）。底色块与文字轨同宽会显得「文字被框顶住」，往外扩到面板边缘则会失去轻盈感。

**行与命中区**：

| 项 | 规格 |
|---|---|
| 行高 | 列表行 32（`h-8`，或 `py-1.5` + `leading-5`）；导航行 36（`h-9`）；菜单行 32 |
| 行高与字号比 | 保持 **2.3–2.7**（13.5px 字 → 32px 行）。低于 2.2 会挤，高于 3 会散 |
| 行距 | 兄弟行 4，父子行 6（见 §3.4.1） |
| 最小命中区 | 可点元素 ≥ **28×28**。图标按钮视觉 20 时，用 `p-1`/`-m-1` 或透明 `::before` 外扩，不放大图标本身 |
| 命中区写法 | 统一用 `hit-area` 工具类（`::after` 外扩 `-4px -2px`，视觉尺寸不变）。相邻的可点元素之间必须留够间隙，使两边的外扩**相切而不重叠** |
| 整行可点 | 列表行必须整行可点（行容器内不要再套一个只有文字可点的内层） |

**图标尺寸**——按「角色」分档，不是按需调：

| 角色 | 档 | 类 | 用在哪 |
|---|---|---|---|
| 交互图标 | 12 | `h-3 w-3` | 时间戳、徽标内、pin、行内 chevron（分组标题**不带图标**） |
| | 14 | `h-3.5 w-3.5` | 行内动作图标、输入框内图标、**树形列表条目前置图标**、模型名前的小图标 |
| | 16 | `h-4 w-4` | **默认档**：导航图标、按钮图标、工具条、表单前后缀 |
| | 20 | `h-5 w-5` | 页面级操作（顶栏按钮）、侧栏导航、设置页行图标 |
| 图标块 | 24 | `h-6 w-6` | 只在 48px 方块/圆形容器里用（`h-12 w-12` + 24 图标），如 hero 图标、导入进度头部 |
| 空态 / 占位 | 28 | `h-7 w-7` | 空列表、无结果、卡片内占位（`StateBlock` 的 icon） |
| 整页加载 | 40 | `h-10 w-10` | 整页 spinner、结果页插画 |

- **同一行只出现相邻两档**（14 配 16 可以，12 配 20 不行）。这一条最容易被破坏——聊天输入框那排曾是 14/16/17/18 四个尺寸挤在一起，肉眼就是「图标大小不一」。
- 不用 `h-4.5`、`h-[17px]` 这类「差一点点」的值：18 和 16 差 2px 看不出「有意为之」，只显得没对齐。
- 品牌标识（`BrandLogo` 的 36px 图标）不属于图标规范，它是 logo。
- **描边**：交互图标（≤20）用 `1.75`，装饰图标（≥24）用 `2`；同排必须一致。勾选标记允许 `stroke-[3]`，品牌插画不在此列。默认不写 `stroke-width` 就是 2。

### 2.6 主题（亮 / 暗）

**唯一开关是 `<html data-theme="light|dark">`**，不许用 class、不许用 `prefers-color-scheme` 媒体查询直接写样式（`dark:` 变体已经被改成跟 `data-theme` 走）。

| 项 | 规则 |
|---|---|
| 怎么切 | 侧栏用户菜单 →「外观」三档：浅色 / 深色 / 跟随。用户没选过就跟随系统；选了「跟随」会清掉 localStorage |
| 首屏 | 主题在 `index.html` 的内联脚本里定，**不能等到 Vue 挂载**——否则会闪一帧白底 |
| 中性阶 | `zinc-50…950` 把值换成 `var(--wb-n-*)`，暗色是另一套手调值（不是明度镜像）。所以全站 2900+ 处 `zinc-*` 一个字都不用改 |
| `white` | 表示**纸面**：日 `#fff` / 暗 `#17171b`。于是 `bg-white` 是深色卡片、`text-white` 是压在浅色填充上的深墨。压在照片/遮罩上的白字必须写字面 `text-[#fff]` |
| 强调色 | 不做整套翻转（同一个 `red-600` 既当字又当底）。浅底 `bg-*-50`、描边 `border-*-200`、文字 `text-*-400..700` 由桥接层按用法分别处理；**实心填充 `bg-*-500/600/700` 不动**，上面的字用 `text-wb-on-solid` |
| 新代码 | 优先语义 token：`bg-wb-surface` / `text-wb-ink` / `bg-wb-hover` / `bg-wb-primary` / `bg-wb-scrim`。`zinc-*` 是兼容桥，不是首选 |

**暗色档取值的依据**（不是凭感觉调）：让**同一档在两种主题下的对比度尽量持平**。日间 `zinc-400` 在白底只有 2.5:1（刻意做弱），暗色就取到 `#83838d`（对 `#17171b` 约 4.5:1）——宁可略强，也不让弱化文字彻底消失。`zinc-500` 日间 5.07:1、暗色 5.5:1，`zinc-900` 两边都是主文字档。

### 2.7 选区与拖拽

桌面应用和网页的手感分界线就在这里：**控件不是文本，内容才是文本**。双击导航项留下蓝色选区、拖动分隔条选中半屏文字，都是「这是个网页」的瞬间暴露。

| 部位 | 规则 | 实现 |
|---|---|---|
| 按钮 / 标签 / 菜单项 / 开关 / 复选单选 | **不可选** | 全局基线 `@layer base` + `:where(...)` 设 `user-select: none`。用 `:where` 把特异性压到 0，任何显式 `select-text` / `.selectable` 都能覆盖回来 |
| 导航里的 `a[href]` | **不可选** | 基线刻意不含 `a[href]`（正文里带链接的段落要能复制），只命中 `nav` / `role=navigation\|tablist\|menu` 下的链接；不在语义容器里的**跳转型**链接（侧栏 `<aside>`、帮助中心「快捷入口」、首页卡片头部的「全部简历」）逐个补 `select-none` |
| 正文段落、输入框、富文本、AI 回复 | **保持可选** | 不加任何全局 `select-none`。审计必须复核「正文段可选率」，防止基线误伤 |
| 拖拽期间 | **整页临时锁定** | `mousedown` 时 `body.userSelect = 'none'` + `e.preventDefault()`（否则按下瞬间就起选区）；`mouseup` 还原 |
| 拖拽收尾 | **必须有多路兜底** | 鼠标在窗口外松开时收不到 `mouseup`，只靠它整页会**永久不可选中**。在 `mousemove` 里判断 `e.buttons === 0` 就地收尾，再监听 `window.blur`（切走窗口时同样漏 `mouseup`）；三条路径统一走一个 `onMouseUp()`，避免重复解绑 |
| 分隔条命中区 | 视觉 16px，有效 ≥ 24px | 用 `after:absolute after:-left-1 after:-right-1` 伪元素外扩，不放大可见线条（同 §2.5 命中区写法） |

判据：任一页面上「可选中文字的交互元素」必须为 **0**，而正文段落的可选率必须为 **100%**。审计按 `getComputedStyle(el).userSelect !== 'none'` 统计，再用双击实测收尾。

---

## 3. 组件规范

基础组件位于 `src/components/ui/`（shadcn-vue 生成后手写改造），通用展示组件在 `src/components/common/`。

### 3.1 Button — `ui/button/Button.vue`

```vue
<Button variant="default|outline|ghost|danger" size="sm|md|icon" :disabled />
```

| variant | 样式 | 场景 |
|---|---|---|
| `default` | 黑底白字（目标 `bg-zinc-900 hover:bg-zinc-800`，存量 `gray-900` 待改） | 主操作，一屏至多一个 |
| `outline` | 白底 `border-gray-200`（待改 zinc-200）`text-gray-900` | 次操作 |
| `ghost` | 透明底 hover `bg-gray-100`（待改 zinc-100） | 图标按钮、工具栏 |
| `danger` | `bg-red-600 text-white hover:bg-red-700` | 删除等破坏性操作 |

- 尺寸：`sm` = `h-8 px-3`；`md` = `h-10 px-4`；`icon` = `h-9 w-9`。统一 `rounded-lg text-sm font-medium`，`disabled:opacity-50`。
- 规则：同一操作区（弹窗底部、卡片尾部）按钮高度必须一致；危险操作旁必须配取消按钮。

### 3.2 弹窗 — 统一外壳 `ui/dialog/AppDialog.vue`

所有弹窗必须基于 `AppDialog`（Teleport + 遮罩 `bg-wb-scrim/40 backdrop-blur-sm` + `rounded-2xl shadow-wb-dialog max-h-[90vh]` + 头部/底部结构），通过 props 定制：`open`（v-model:open）、`title`/`description`（默认头部）、`maxWidthClass`、`bodyClass`/`headerClass`/`footerClass`、`showClose`/`overlayClose`；`#icon` 插槽加头部图标，`#header`/`#footer` 插槽全自定义。确认类弹窗用 `ConfirmDialog`（已构建于 AppDialog 之上）。默认头部 = title/description + 右上 X；默认底部容器 = `border-t border-zinc-100 bg-zinc-50 px-5 py-4`。

```
<Teleport to="body">
  <Transition>                                   ← 只管离场（opacity 100ms）
    <div 遮罩: fixed inset-0 z-modal flex items-center justify-center p-4
              wb-anim-scrim bg-wb-scrim/40 backdrop-blur-sm @click.self=关>
      <div 面板: wb-anim-panel bg-white rounded-2xl shadow-wb-dialog w-full max-w-sm overflow-hidden>
        头部: px-5 py-4 flex gap-3
              左: w-10 h-10 rounded-full 图标圆底（破坏性 red-50/red-600，否则 blue-50/blue-600）
              中: 标题 text-zinc-900 font-semibold text-[16px] + 描述 text-sm text-zinc-500
              右: X 关闭钮 text-zinc-400 hover:bg-zinc-100
        底部: px-5 py-4 bg-zinc-50/50 border-t border-zinc-100 flex gap-3
              取消: flex-1 h-10 rounded-xl border-zinc-200 bg-white text-zinc-700
              确认: flex-1 h-10 rounded-xl text-white（破坏性 red-600，否则 zinc-900）
```

- Props 约定：`open`（v-model:open）、`title`、`description`、`confirmText`、`destructive`。
- 规则：确认按钮触发异步时由调用方自行置 loading/禁用；遮罩点击 = 取消。
- **交互基线（Ticket 17）**：`AppDialog` 内置 Esc 关闭、堆叠弹窗的 Esc 归属栈、引用计数式 body 滚动锁、打开时聚焦面板 / 关闭时归还焦点，以及 `role="dialog" aria-modal="true"`。共享状态放在 `ui/dialog/dialogState.ts`（**不能**写在 `<script setup>` 里——那里的顶层变量是每实例一份，无法跨弹窗协调）。同时打开多个弹窗时，只有最上层响应 Esc，关掉一个不会提前解锁滚动。

### 3.3 表单控件

| 控件 | 文件 | 关键样式 |
|---|---|---|
| Input | `ui/input/Input.vue` | `h-10 w-full rounded-lg border-zinc-200 px-3.5 text-[14px]`，hover `border-zinc-300`，focus `border-zinc-500`，`placeholder:text-zinc-400` |
| Textarea | `ui/textarea/Textarea.vue` | 同 Input 圆角/边框风格（`rounded-lg`）；自动增高，`rows` 决定最小高度，内容超出 `maxHeight` 后改为内部滚动 |
| Select | `ui/select/Select.vue` | radix-vue SelectRoot；默认 `h-10 border-zinc-200`，**打开态** `border-zinc-900 ring-1 ring-zinc-900`；`ghost` variant `h-8` 透明底用于工具栏内嵌下拉；面板 `rounded-xl border-zinc-200 shadow-wb-popup z-popover`，选中项 `focus:bg-zinc-100` |
| Label | `ui/label/Label.vue` | 表单标签 |
| Switch | `ui/switch/Switch.vue` | 布尔开关 |
| DateTimePicker | `ui/DateTimePicker.vue` | 日期时间选择 |

**规则**：表单控件高度统一 `h-10`（ghost 档 `h-8` 仅用于工具栏内嵌，composer 工具条内为 `h-9` 以对齐 36px 圆钮；设置页这类密集表单允许整页降到 `h-9`，但必须与同页 `Button size="sm"` 对齐）；圆角统一 `rounded-lg`（8px 控件档）——原先 Input/Textarea 用 `rounded-xl`（12px）与 Button 的 8px 并排时不协调，已收敛；表单标签一律配 `Label` 或带 `for` 的 `<label>`；错误文案 `text-sm text-red-600 mt-1.5`；表单纵向间距 `space-y-4` 起步。多行文本一律用 `Textarea` 组件；仅在透明底内嵌、等宽小字配置、需用户拖拽高度或复杂键盘交互（如 AI 对话输入框）时才手写 `<textarea>`，此时仍须遵循上面的边框与圆角规范，不要再用 `rounded-xl`。

### 3.4 展示组件

| 组件 | 关键样式 | 备注 |
|---|---|---|
| 卡片 | 无组件，按规范手写：`rounded-xl border border-zinc-200 bg-white`（列表卡可 `ring-1 ring-zinc-200/70`），**不加阴影** | 原 `ui/card/Card.vue` 于 2026-11-14 移除（全项目零引用） |
| 状态徽标 | `rounded-full px-2.5 py-1 text-xs font-medium`；彩色徽标按语义色 `-50` 底 + `-600/700` 字 | 无组件，按规范手写（原 `ui/badge/Badge.vue` 于 2026-11-14 移除） |
| 模式切换 tab | `h-7 rounded-lg px-2.5`，选中 `bg-zinc-100 text-zinc-900`，未选中 `text-zinc-500 hover:bg-zinc-50`，容器无底色只留发丝线 | 无组件，按规范手写（原 `ui/tabs/Tabs.vue` 于 2026-11-14 移除）；用于工作区内容编辑 / Flow Agent 切换、模板分类 |
| Pagination | `ui/pagination/PaginationFooter.vue` | 列表分页统一用它 |
| EmptyState | `common/EmptyState.vue` | 空状态统一入口 |
| BrandLogo | `common/BrandLogo.vue` | 品牌标识 |

### 3.4.1 树形列表行（侧栏「分组 → 简历 → 会话」）

三层结构（`layout/WorkspaceSidebar.vue`）：**分组标题独占一行且无图标，图标属于条目**。层级靠「图标 + 选中态」表达，文字轨不再逐级递进；容器始终不缩进，否则选中底色会比父行短一截。改前是「图标 + 简历 + 计数」合成一行、条目反而没有图标，分组标题文字（40 轨）比条目文字（20 轨）还靠右，层级是倒的。

| 部位 | 规格 |
|---|---|
| 分组标题行 | `mt-4 h-6 px-5`，**无图标**；标签 `text-xs font-medium text-zinc-500`（侧栏例外，不加 `tracking-wider`，中文加字距会散），计数 `tabular-nums text-zinc-400`；文字落在 20 轨，与下面条目的图标上下对齐。列表容器 `mt-1.5`；简历支持多份同时展开（`Set`，切对话不收起其他简历） |
| 父行（简历条目） | `rounded-md`，行内 `pl-3 pr-2 gap-1.5`：前置 `FileText` 图标 `h-3.5 w-3.5 text-zinc-600` 落在 20 轨，标题落在 40 轨；未选中 `text-zinc-700 hover:bg-zinc-200/50`，独占选中 `bg-zinc-200/60 text-zinc-900`；标题固定 `font-medium`（父级不参与「选中加粗」，否则和子行抢重量）。文字右移一轨后长标题更易截断，由 `:title` 兜住 |
| 父行（子项选中时） | `text-zinc-900 hover:bg-zinc-200/50`，**静止态无底色**：选中信号只给子行，同一时刻只有一处底色；收起后子行不可见，父行才回到 `bg-zinc-200/60`。行内「新建对话 / 展开箭头」hover 只变图标色（`hover:text-zinc-800`），不再在整行底色上叠第二层底 |
| 子行（会话） | 容器不缩进（`w-full` 与父行等宽）、`relative`，`pl-8 pr-2` → 文字 **40 轨，与父行文字同列**；置顶 `Pin` 用 `absolute left-3` 落 20 轨图标槽，不推文字。选中 `bg-zinc-200/60 text-zinc-900 font-semibold`，未选中 `text-zinc-600 hover:bg-zinc-200/40 hover:text-zinc-900` |
| 「新对话」行动作 | `pl-3` + `Plus`(14) + `gap-1.5`：图标 **20 轨**、文字 **40 轨**，与父行的图标 / 文字分别同列 |
| 「查看更多 (N)」 | 会话数 > 5 才出现；`pl-8` → 文字 40 轨，`text-[12px] text-zinc-500` + `ChevronDown`；展开后文案「收起」、箭头 `rotate-180` |
| 行间距 | 父子之间 `mt-1.5`，兄弟行之间 `mb-1`（4px）——**不留空隙会让相邻两块底色粘成一条**，「新对话」「查看更多」这类行动作也走同一间距 |
| 行内元信息 | 时间戳 `text-[11px] text-zinc-400`，hover 时整块换成操作图标（置顶 / 删除）。父行有常驻展开箭头占 22px，会话行用 `w-4` 占位（16 + `gap-1.5` 6）抵消，父子时间戳右缘同为 193；占位在 hover 时一起收起让位给按钮 |
| 色阶 | 条目常驻图标 `text-zinc-600`（`#545454`）→ 分组标签 `text-zinc-500`（`#6e6e6e`）→ 计数 `text-zinc-400`（`#a3a3a3`），三档递减。比 §2 全站「分组标签 `zinc-400`」深一档：侧栏底色本就是浅灰，且要和 WorkBuddy 的近黑图标对齐。hover 才出现的操作图标、搜索框 placeholder 图标、时间戳仍留 `zinc-400` |
| 搜索结果分组 | 「简历 / 对话」两个标题同规格（无图标、`px-3` → 20 轨），条目已有 `Files` / `MessageSquare` 图标（`text-zinc-600`）→ 文字 40 轨；这是新层级的天然样板 |

判定口诀：**底色按父行宽度拉满，层级交给图标与选中态；分组标题不带图标，图标只属于条目，所有条目文字同落 40 轨**；选中靠加粗 + 底色，hover 只换底色。

### 3.5 Toast（轻提示）

非组件，统一调用 `showGlobalToast(message, "success" | "error")`（`src/utils/toast.ts`）：底部居中 `bottom-10`，黑底 `bg-zinc-900 rounded-xl shadow-wb-popup`，图标 `emerald-400`（成功）/`red-400`（失败），3s 自动消失，全局单例。**禁止**在业务组件里再造 toast/悬浮提示。

### 3.6 信息卡片与分类筛选（信息库）

「把一堆条目平铺出来」时的统一写法，见 `views/WorkspaceInfo.vue`。

| 部位 | 规格 |
|---|---|
| 网格 | `grid grid-cols-1 gap-3 sm:grid-cols-2`；卡片等高（`flex flex-col` + 底部 `mt-auto`），窄屏单列 |
| 卡片 | `rounded-xl border border-zinc-200/70 bg-white p-4`，hover 只改边框 `hover:border-zinc-300`，不加阴影位移 |
| 分类徽标 | `rounded-md bg-zinc-100 px-1.5 py-0.5 text-xs font-medium text-zinc-500`（灰底，不用彩色） |
| 标题 | `text-[14px] font-medium leading-5 text-zinc-900 line-clamp-2` |
| 摘要 | `text-[13px] leading-relaxed text-zinc-500 line-clamp-2` |
| 标签 | `rounded bg-zinc-50 px-1.5 py-0.5 text-xs text-zinc-500`，前缀 `#`，最多展示 4 个 |
| 底部元信息 | `text-xs text-zinc-400`（使用次数 · 相对时间），右侧操作 `rounded-md px-2 py-1 text-xs font-medium text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900` |
| 悬浮操作 | 编辑/删除图标 `h-7 w-7`，容器 `opacity-0 group-hover:opacity-100 group-focus-within:opacity-100`，并加 `touch-always-visible`（触屏常显） |
| 分类 chips | `h-8 shrink-0 rounded-lg px-2.5 text-[13px] font-medium`，选中 `bg-zinc-900 text-white`（计数 `text-white/60`），未选中 `text-zinc-600 hover:bg-zinc-200/60`；容器横向滚动 `scrollbar-none -mx-1 overflow-x-auto px-1`，计数用 `text-xs text-zinc-400` |
| 骨架屏 | `h-32 animate-pulse rounded-xl bg-white/70 ring-1 ring-zinc-200/60`，与卡片同尺寸同圆角 |
| 空态 | `rounded-xl border border-dashed border-zinc-300 bg-white/60 px-6 py-14 text-center`，图标 `text-zinc-300`，标题 `text-[13.5px] font-medium text-zinc-700`，说明 `text-[13px] text-zinc-500`（搜索无结果与库为空用两套文案） |

规则：卡片不做整块悬浮放大，交互反馈只靠边框、底色与文字颜色；一屏只允许一个主操作（右上「新增信息」），其余入口用 outline/ghost。

### 3.7 待确认卡（简历修改 + 信息入库双通道）

对话里 AI 的产出可能同时包含「简历修改」与「待入库的信息条目」，卡片要在一处说清。

- 触发：`message.optimized_resume_data` 或 `message.pending_info_fragments?.length` 任一存在即算 `pending`。
- 文案：`AI 准备了简历修改` / `AI 准备了简历修改，并整理了 N 条信息` / `AI 整理了 N 条信息，确认后保存到信息库`。不放工具名、不放原始字段，用户只需要知道「有什么等着我决定」。
- 条目预览：最多 3 条，`flex min-w-0 items-center gap-1.5 text-xs text-zinc-500`，分类徽标 `rounded bg-zinc-100 px-1 py-0.5 text-xs`，超出显示「等 N 条」。
- 按钮层级（三个角色，从左到右依次降级）：
  1. **主**「应用」/「保存到信息库」——`Button size="sm"`，`bg-zinc-900 px-4 text-white`，点了就落库；
  2. **次要**「逐条审阅」——`h-8 rounded-md px-3 text-[13px] font-medium text-zinc-600 hover:bg-zinc-100`，只在有简历修改时出现，切到 diff 审阅模式；
  3. **文字**「放弃」——`h-8 rounded-md px-3 text-[13px] font-medium text-zinc-500 hover:bg-zinc-100`，位置最左（`mr-auto` 之后的第一个）。
- 结果态：`CheckCircle2` + 「修改已生效」/「信息已保存到信息库」；取消态区分「修改已取消」/「已忽略」。同一会话只有最新一条 pending 可操作，更早的显示「已有更新版本的修改待处理」。
- 点「逐条审阅」进入的**审阅台**：它接管左栏、一次列出**全部模块**的变更，每块分「修改前（只读）/ 修改后（可微调）」，不再按模块 tab 逐个翻。

### 3.7.1 技能卡（对话空态）

空态是「选一个技能」的入口，不是欢迎语。

- 标题 `想改哪一部分？`（`text-[20px] font-semibold tracking-tight text-zinc-900 sm:text-[22px]`），副标题 `text-sm text-zinc-500`：`选一个技能，或直接说你看到了什么问题`。
- 卡片：两列网格（`sm:grid-cols-2 gap-2`），每项是 `button`，`flex items-start gap-2.5 rounded-lg px-3 py-2.5 hover:bg-zinc-100`；图标 `h-4 w-4 text-zinc-400 group-hover:text-zinc-600`。
- 行内排版：名称 `text-sm font-medium text-zinc-900` + 参数提示 `text-xs text-zinc-400`（如 `<粘贴岗位描述>`）同行；说明 `text-[13px] leading-5 text-zinc-500` 换行。
- 带参数的技能点击后把 `/名称 ` 预填进输入框（不直接发送），无参数技能直接发送 `/名称`；输入 `/` 弹出的菜单用同一份数据，`/名称` 用 `font-mono text-[13px]`。
- 图标在 `lucide-vue-next` 里选语义明确的（诊断=Stethoscope、JD匹配=Target、重写=SquarePen、润色=Wand2、翻译=Languages、开场白=MessageCircle），**不使用 emoji**。

### 3.8 三态：加载 / 空 / 错误

三态只有一套写法，组件是 `components/common/StateBlock.vue`（`tone: "empty" | "error"`）。

| 状态 | 用什么 | 规则 |
|---|---|---|
| 加载 | 首屏骨架 / 行内 spinner | 骨架**只要求形状像**（骨架侧栏 220 而真实 280 也可以）；翻页或筛选时保留旧数据 + 局部 loading，**不要清空重绘**，否则页面闪一下 |
| 空 | `StateBlock tone="empty"` | 必须区分「真的没有」与「筛选没命中」：后者给「清空筛选 / 查看全部」动作，文案里带上关键词 |
| 错误 | `StateBlock tone="error"` | **永远不要用空态表达错误**。「还没有简历」如果其实是一次 500，用户会照着引导去重复创建；首屏失败整块换成错误态并给「重试」，已有数据时只 toast 并保留旧列表 |

配套规则：

- **整块区域为空**（页面主区、列表区）才加 `frame`（虚线框）；表格单元格、抽屉、弹窗里不加框，用 `compact`。
- **文案**：接口返回的中文提示原样透传（如「登录已过期」）；`Network Error`、`timeout of 15000ms exceeded` 这类传输层英文**不展示给用户**，换成「网络或服务暂时不通，检查连接后重试。」并把原始错误 `console.error` 出来给开发看。
- **按钮**：状态块里的按钮用 `Button variant="outline" size="sm"`（次要动作用 `ghost`），不要手写 `h-8 rounded-lg border-...`。
- 状态块整体垂直居中在内容区，不要贴顶；`frame` 态左右各留 `px-6`。

### 3.10 文案（microcopy）

界面上所有用户可见的中文都按这一节写；写代码时顺手改，不做二次「文案优化」轮次。

**时间**：统一 `utils/time.ts` 的 `formatRelativeTime()`，不要再在组件里手写。

| 距今 | 展示 |
|---|---|
| < 1 分钟 | `刚刚`（信息库可加后缀 `刚刚更新`） |
| < 1 小时 | `12 分钟前` |
| < 24 小时 | `12 小时前` |
| < 48 小时 | `昨天` |
| < 7 天 | `3 天前` |
| 更早 | 当年 `10月20日`，跨年 `2025年10月20日` |

**数字与单位**：数字与中文单位之间加一个空格——`3 份`、`12 次`、`近 10 次平均`；百分数、金额不加（`82%`、`¥0.02`）；四位数以上用 `toLocaleString("zh-CN")` 加千分位。

**中英混排**：中文与英文/数字之间加一个空格——`AI 生成简历`、`PDF 导出`、`Vue3` 这类技术名保持原样。

**标点**：中文句子用全角（，。：；），句末不加句号的情况只限标签、按钮、短提示；说明句、错误提示要加「。」；不用感叹号。

**按钮动词**：

| 场景 | 用 | 不用 |
|---|---|---|
| 提交表单并关闭 | `保存` | 确定、提交、完成 |
| 新建实体 | `新建简历` / `创建简历`（同一入口只选一种） | 添加 |
| 破坏性操作 | `删除` / `清空` / `全部清除` | 确定 |
| 二次确认 | 重复动作动词（`删除`、`清空`、`覆盖`） | 是、好的、OK |
| 取消 | `取消` | 关闭 |
| 选择类浮层的确认（日期/时间/颜色） | `确定`（这是「确认选择」，不是保存表单） | 保存 |

**错误提示**：`<对象><动作>失败`，需要时可加「，请重试」。技术细节（`Network Error`、状态码、堆栈）不进界面，进 `console.error`（见 §3.8）。

**空态**：`还没有 X` / `没有匹配的 X`，最多再补**一句**「下一步点哪里」；不写用途解释、不写第二句。不要写「暂无数据」。

**说明性文字的取舍**：

1. **先删，再谈补偿**。标题、字段标签、按钮文案、列表结构能说清的，一律不再加文字。删完回头看：新手还能不能找到下一步？能 → 到此为止。
2. **每个区块下不写描述句**。卡片头只有标题（+ 状态徽标），不写「本卡统计什么」；页面头只有标题，不写「本页能做什么」。
3. **不写教学段落与原理讲解**。要讲「这是什么」，挂在标题旁的 `FieldTip`（ⓘ + 悬停气泡）；不在正文里铺开。
4. **不写复述结构的元文案**：`只需三步`（下面就是三步）、`点击卡片即可应用`（卡片本来就是按钮）、英文 eyebrow（`User Center` / `Announcements` 与中文标题同义）都删。
5. **能进控件就不进文字**：把解释写进选项 label（`顺序（按列表依次尝试）`）、写进占位符、写进页签（`已勾选 N` / `所有模型`），都比另起一段强。
6. **必须保留**：表单标签与 `aria-label`、空态的下一步、状态与后果（`关闭后原链接立即失效`、`保存将移除 N 个模型`）、破坏性操作的二次确认与不可恢复说明、格式/数值约束（压成一行，如 `JPG / PNG，≤ 5MB`）。
7. **营销页例外**：`components/home/*` 的标题与 feature 描述是页面内容，按内容写；但同样删掉复述结构的句子。

### 3.9 新组件准入规则
按优先级：

1. **复用**：先找 `src/components/ui/` 与 `src/components/common/`，props 不够用优先扩展现有组件。
2. **生成改造**：`ui/` 没有对应物时，用 shadcn-vue CLI（`components.json` 已配置）生成到 `ui/` 下，再去掉用不到的 API、把样式统一到本文档规范（替换其默认 slate/gray 为 zinc）。
3. **手写**：仅当控件足够简单（一个 div 级别的静态布局）才允许在业务组件内手写；**弹窗、下拉、日期选择、拖拽类复杂控件一律禁止业务内手写**。
4. 命名：`ui/` 下 PascalCase 单文件或多文件目录（如 `button/Button.vue`）；业务组件按域归目录（`editor/`、`resume/`、`ai/`、`admin/`、`home/`、`preview/`、`announcement/`、`layout/`）。

### 3.11 服务商接入卡（管理后台 · 模型配置）

「一条记录里含身份、密钥、子项集合、端点」的接入形态（模型服务商最典型）。参考 magpie 的服务商卡：**列表里每一行是一条摘要，点开才展开成表单**；不再把接入拆成「新增/编辑/再加子项/拉取子项」多个弹窗，也不再让每条记录都摊开成一份长表单。

| 部位 | 规格 |
| --- | --- |
| 卡片 | `rounded-xl border border-zinc-200 bg-white`，无阴影，`overflow-hidden`（收起时的 hover 底不能溢出圆角）；头部 `px-4 py-3` 放摘要，展开时头部补 `border-b border-zinc-100` |
| 摘要行 | 整行是一个按钮（`aria-expanded`）：第一行 `Server` 图标 + 名称 + 标识徽标 + 状态标记（`未保存的改动` / `未配置密钥`，琥珀色 11px）；第二行缩进 24px 的灰字 = `域名 · N 个子项 · 前三个名称`（超过 3 个补「等」），整体 `truncate`。右侧读数（余额 / 套餐用量）+ 尾部 `ChevronRight`，展开时 `rotate-90` |
| 收起/展开 | 收起 = 只留摘要行，表单 `v-if` 不渲染（DOM 里没有输入框）× **收起即放弃草稿**；展开态由父级 `expanded` 决定，**Boolean prop 缺席会被 Vue 转成 `false`**，新增卡要显式传 `true` |
| 一次只开一张 | 父级持 `openKey`；点另一行、点「新增」、复制、收起自己都要过同一道 `requestOpen()`。当前卡有未保存改动时挂起意图并弹 `ConfirmDialog`（「放弃未保存的改动？」/ `放弃改动` · `继续编辑`），确认后才切换 |
| 顺序 | 身份（名称/ID）→ **密钥** → 套餐（仅套餐型厂商）→ **端点** → 子项（模型）→ 用量。端点必须排在子项之前：拉取/测试子项都要用上面刚填的地址与密钥，顺序颠倒会让操作者回头找。标签写「密钥」不写「账号」——它就是一个 API Key，不是登录凭据 |
| 套餐 | 套餐型厂商在端点上方多一行 `套餐`：分段按钮 `按量付费` / `Coding Plan` / `Agent Plan`（样式同模型标签页，`bg-zinc-100` 底 + 选中项 `bg-white`），右侧灰字写当前那一档的含义。**切套餐就是换 Base URL**——额度只在那一个地址上抵扣，让操作者手抄地址必然抄错。地址认不出来时三档都不高亮，灰字换成「当前地址不是上面三档之一：套餐额度不会抵扣，按量计费照常扣」 |
| 用量凭证 | **按厂商渲染**（火山方舟 `ark.*.volces.com` 任意路径、阿里百炼 `token-plan.*`、腾讯云 `tencentmaas.com/plan`），字段名按各家叫法：火山 `AccessKey ID` / `Secret Access Key`，阿里 `AccessKey ID` / `AccessKey Secret`，腾讯 `SecretId` / `SecretKey`。火山的**按量付费也算在内**——同一个控制台同一对密钥，只是那时读不到套餐额度，标题写「云账号密钥」、提示写明「用不上，切到套餐才用它读额度」，别让人以为填了就有数。非这类厂商的卡片里**不出现这一块**，也没有「高级」折叠 |
| 标签轨 | 两列栅格 `grid-cols-[56px_minmax(0,1fr)] items-start gap-3`；标签 `pt-2 text-xs font-medium text-zinc-500`，内容列自成一列，长错误/说明缩进在同一列 |
| 控件 | 行内输入统一 `h-10 rounded-lg`；密集子面板（模型资料）可降到 `h-9`，同面板内保持一致 |
| 子项多选 | 两个标签页写「已勾选 N」与「所有模型」——**勾选就是 Agent 可见集合**，不要起「已接入 / 供应商列表」这类要猜意思的名字；一行提示写明「只有已勾选的会出现在对话选型里」。芯片：选中 = `rounded-md border-zinc-300 bg-zinc-100 text-zinc-900` + `Check`，未选 = `border-zinc-200 bg-white text-zinc-500`。**不用胶囊**（§0-12） |
| 上游列表 | 超过 24 条才出过滤框（否则挤占芯片行），过滤同时匹配 id 与名称；`全选 / 全不选` 只作用于当前可见（筛后）的集合 |
| 资料自动填 | 拉列表时服务端就用 models.dev 把**上下文窗口、最大输出、是否支持图片**一起查回来，勾选即得到填好的资料，**拉取时覆盖手填值**（拉错了点取消可回滚，写盘仍要点保存）。手抄厂商文档是最容易出错的一环，不该让操作者做 |
| 推理强度 | 每个子项一格 `推理强度`（`h-9`，宽 104）。**选项就是上游参数原词**：`default / off / minimal / low / medium / high / xhigh / max`，不翻译成「均衡 / 深度」——这些词要跟厂商文档对得上，中文只写在标题下方的说明里。`default` = 不下发 `reasoning_effort`，跟随模型默认；选了具体档位会同时把该模型标成推理模型（`reasoning: true`），否则 pi 只给它 `off` 一档，档位会被静默夹回去 |
| 操作区 | 芯片下方一行：添加（输入 + 按钮）、重新获取、测试模型、模型设置、清除；`全选 / 全不选` 只作用于当前标签页。**连通性测试只保留这一处批量入口**，模型资料面板里不再给每个子项挂一个测试按钮（一屏十几个闪电图标，点谁都一样） |
| 底部 | 左 `移除 / 复制`，右 `取消 / 保存`；有删除或新增时在保存按钮左侧写一句数量提示。**保存成功后自动收起**回摘要行（行里已是保存后的样子） |
| 草稿语义 | 所有改动先落草稿，保存时**一次写请求**带上身份/端点/密钥与子项增删改，由服务端一次落盘；取消整体回滚；头部显示「未保存的改动」 |
| 先测后存 | 拉上游列表、探测都用「卡片里当前填的值」，**不要求先保存**：新建卡也能先看清楚有哪些子项再决定接不接，避免「先建半个服务商」 |
| 密钥 | 只回显掩码 + `使用中`；替换需重新填写，环境变量（`$VAR`）与明文二选一，输入框永远不回填真实密钥 |
| 端点 | 协议标记（`rounded-md bg-zinc-100 text-[10px]`）+ 地址输入 + 测试按钮；提示写清「带不带 `/v1` 都能用」 |
| 只读记录 | 不可编辑的记录（faux 演示服务商）渲染同构的单行摘要：图标 + 名称 + 标识 + `只读` 标记 + 右侧子项数，第二行灰字列子项名；**没有按钮、没有展开**，不给出会失败的操作入口 |

四条硬约束：

1. **取消勾选要先查引用**：被子项集合（路由组、引用该子项的策略）引用时不允许直接取消，提示先解绑，否则提交会在半途失败。随服务商一起提交的删除，服务端要在写盘前用同一判据再拦一次。
2. **保存要原子**：服务商与子项放在同一次写盘里。分成「建 → 导入 → 改 → 删」多请求时，中途失败会留下半套数据，界面只能刷新回退、用户还得重来。
3. **保存中禁用而不是并发提交**：一次写盘会重建运行时（约 1s），按钮显示「保存中…」并禁用整卡操作；失败时保留草稿，供就地重试。
4. **收起与切换都会丢草稿**：静默丢掉用户刚敲的内容是最伤的一类交互；任何让草稿失效的动作（点别的行、点新增、复制、收起自己）都必须先问，确认按钮写「放弃改动」而不是「确定」。

### 3.12 模型定价表（管理后台 · 模型配置）

「目录里有一组模型，每个模型一套价格和开关」的形态。一条目录模型一行，不再先「新建策略」再「选目录模型」——多出来的那层概念会让同一个模型出现好几条互相打架的定价。

| 部位 | 规格 |
| --- | --- |
| 容器 | `rounded-xl border border-zinc-200 bg-white` + `overflow-hidden`；头部 `px-5 py-4`、`border-b border-zinc-100`；表格区 `overflow-x-auto`；底栏 `bg-zinc-50/60` + `border-t` |
| 行来源 | 目录里的每个模型与路由组各一行（`GET /admin/model-pricing` 直接按目录拼），**不是按已有配置拼**——没定价的模型也必须看得见，否则「哪些还没定价」永远发现不了 |
| 行结构 | 名称（`truncate` + `tooltip` 给全名）+ `provider/model` 标识 + 徽标（`多模态` / `1M 上下文` / `路由组 N 个`）；价格三格；`一轮约`；`上架`；`默认`；尾部 `ChevronRight` 展开「更多」 |
| 价格三列 | `起扣 / 次`、`输入 / 百万`、`输出 / 百万`，右对齐 `tabular-nums`；**留空 = 不单独定价、按兜底价扣**，占位符就写兜底价（灰 `text-zinc-300`），不能拿「建议价」冒充——两者差好几倍，混着显示会让人以为价已填好 |
| 一轮约 | 派生列，写 `≈ 33 点`：`起扣 + 2000×输入/百万 + 500×输出/百万`（「一轮 300 字对话」的统一口径）。没定价但有建议价时这一格变成动词 `用建议 33 点`，点一下才落价 |
| 上架 / 默认 | 两个方形勾选框（`rounded`，没有胶囊）。`上架` = 出现在用户的模型选择器里；`默认` = 单选，用户没手选时按它对话，**默认行自动保持上架**，想关掉先换默认（前端拦 + 服务端兜） |
| 更多 | 展开行放 `历史消息条数`、`排序值`、上游价与建议价（`$0.15 / $0.6 每百万 token · 建议 20 起扣 + 3,240 / 12,960`）；目录里已不存在的定价行在这里给「移除这行定价」。条数的初始值取后端 `defaults.context_messages`（即全局 env `AI_SERVICE_CONTEXT_MESSAGES`），**不在前端写死 12**；清空或越界在提交时被拦成「只能填 1–40 的整数」，不会打到后端换一句 422 |
| 缺行 | 定价行还在、模型已从目录消失（换服务商 / 取消勾选）时**照样列出来**并挂琥珀色 `目录中已不存在`，不让它静默消失；服务商删了模型却留着一条扣费行是最难查的一类账 |
| 建议价 | 头部 `按上游价补全 (N)` 只补「三个价格都没填」的行，已有价一律不动；单行建议走「用建议」动词，不自动落价。系数与取整见 `backend/app/services/model_pricing.py` |
| 保存 | 整表覆盖（`PUT /admin/model-pricing`）：表里有什么就是什么。头部与底栏各一个保存按钮，脏状态在底栏写「有未保存的改动」+ `放弃`；保存中禁用全表 |
| 窄屏 | `min-w-[640px] lg:min-w-[820px]`；`lg` 以下隐藏派生列 `一轮约`（省 104px），1000 视口下容器约 700 能整表放下；价格列宽 92/104/104，开关列 60 |
| 空态 | 目录里没有模型时整块换成「先在上面接入服务商并勾选模型」，不给一张空表 |

五条硬约束：

1. **一行一个模型**：`ai_model_configs.model_ref` 加唯一索引（0041 迁移并合并历史重复行）。以前允许同一 ref 建多条，计费只命中排序最前的一条，其余价格静默失效。
2. **默认模型必须上架**：单选且 `is_active ⇒ is_chat_selectable`，否则「默认」在用户的选型器里根本不存在，前端还拦着不让取消上架。
3. **未定价不隐藏**：没填价格的行照常显示、照常能上架（按兜底价扣），但要能一眼看出「这行没单独定价」——靠占位符与 `用建议` 动词，不靠颜色小点。
4. **价格输入用 `type="text" inputmode="decimal"`**：`type=number` 在 Chromium 里不吃 `text-align: right`（数字看着居中、与表头不对齐），滚轮还会在翻页时误改数值；千分位在解析时剥掉（`3,240` 认）。
5. **整表覆盖要能吃下并发的目录变化**：保存前若目录里新增了模型，表里没有它 = 保存后它没有定价行（不影响它按兜底价上架，因为它本来就得先被勾选）；目录里删掉的模型，其定价行会出现在「缺行」里等人工决定。

### 3.13 用户端「自定义模型接入」（模型与技能 · BYOK）

用户只接**一个**自己的模型，形态不是后台那张「多服务商管理表」，而是一段内联表单。但「手抄地址、手填模型名、手查上下文长度」这套不该让用户做——凡是后台已经能自动填的，这里同样自动填。

| 部位 | 规格 |
| --- | --- |
| 服务商 | 一排方形 chip（`rounded-lg border px-2.5 py-1.5 text-[12px]`），选中 `border-zinc-900 bg-zinc-900 text-white`，未选白底描边。点击同时填 `名称` + `接入地址`，并清空已拉到的模型列表。**不是下拉**——8 家里挑一家比展开下拉再找快，且一眼看到支持哪些 |
| 套餐 | 选到火山方舟时多一行三档（`按量付费 / Coding Plan / Agent Plan`），点了直接换 Base URL，右侧灰字写当前档的含义；地址认不出来时三档都不高亮，灰字换成「套餐额度不会抵扣」。与后台 §3.11 同一套 `PROVIDER_PLANS` |
| 名称 / 地址 | 仍可手改。自建网关不选服务商，直接填地址即可（chips 全部不高亮） |
| 模型 | 单独一块白底小卡：标题行 `模型 · 当前名 · 1M 上下文 · 支持图片` + 右侧 `获取模型列表`（拉到过就变 `重新获取`）；下面是搜索框 + `max-h-52` 列表，每行 `model id` + 右侧上下文读数 / `图片` 标记，选中行带 `Check` 与 `bg-zinc-100` |
| 选中的效果 | 点一行 = 填 `model` + `context_window` + `max_tokens` + `supports_image`（`input` 含 `image` 即为真）。**必须按后端上下界夹住**：models.dev 给的最大输出常是 393216，而 `UserAiCredentialIn` 只收到 65,536，不夹住保存就 422 |
| 兜底手填 | 列表下方留一个「也可以直接填模型名」输入框。上游不实现 `/models` 的兼容层只能手填，别把这条路堵死 |
| 更多设置 | 上下文长度 / 最大输出 / 推理强度收进折叠行，标题右侧用灰字显示当前三个值。这些值已由所选模型填好，只在要覆盖时展开。推理强度的选项与后台同源（`@/utils/reasoningEffort`），同样是英文档位 `default / off / minimal / low / medium / high / xhigh / max`；`xhigh`、`max` 要上游认才生效，不认时 pi 会退到 `high`，提示语里写明这一点 |
| 换地址 | 地址一变就清空上一家的模型列表 —— 留着会把 A 家的模型配到 B 家的地址上 |
| 不匹配提醒 | 列表拉回来了、当前模型名却不在里面时，在列表上方给一条琥珀提示「是不是换了服务商没换模型」，**不擅自改用户填的名字** |
| 保留项 | `测试连接` 仍在（它验的是密钥与模型名，与拉列表互补）；三个开关（支持图片 / 设为默认 / 启用）留在底部 |

四条硬约束：

1. **不重复实现**：预设、套餐地址、上下文读数格式都来自 `@/utils/modelProviders`（后台与本页共用）。各写一份必然对不上，而地址少一段的后果是静默按量计费。
2. **拉列表不落盘**：`POST /user-ai/models/remote-models` 只读，密钥是本次请求的入参，不写库；`api_key` 留空则用 `credential_id` 那条已存的（改地址重拉不必重填）。
3. **SSRF 双保险**：schema 的 `_normalize_base_url` 拦字面内网地址，接口里再过一次 `probe_public_url`（DNS 解析后校验）。用户自带地址是这个功能唯一的攻击面。
4. **数据不在前端编**：拿不到 models.dev 资料时只填 id，不猜上下文（`context_window: null` 就不动表单里的值）。

---

## 4. 布局模式

断点：`sm` 640 / `md` 768 / `lg` 1024。移动优先，降级规则各模式内注明。

**栅格列数用容器查询，不用视口断点。** 侧栏 + 二级导航会吃掉 300–450px，视口 `sm` 触发 4 列时容器可能只剩 500px（统计卡就是这么被挤坏的）。凡是「卡片网格」这类列数随可用宽度变的容器，父层加 `@container`，子层用 `@2xl:grid-cols-4`（672px）而不是 `sm:grid-cols-4`。

**整页布局切换同理**：编辑器的三栏 / 单栏按 `workspace-surface` 的实测宽度判断（阈值 900px），不用 `window.innerWidth < 768` 配 `md:` 断点。视口够宽不等于主区够宽。

### 4.1 用户端框架 — `layout/MainLayout.vue`

- sticky 顶栏：`sticky top-0 z-20 border-b border-zinc-200/60 bg-white/80 backdrop-blur-md`，内容行 `h-16 max-w-7xl mx-auto px-4 sm:px-6`。
- 页面内容统一 `max-w-7xl mx-auto px-4 sm:px-6` 容器宽度。
- 移动端：汉堡菜单展开全宽下拉层（`sm:hidden`，`bg-white/95 backdrop-blur-xl`）；未登录直接显示登录/注册按钮。

### 4.2 简历编辑器 — `views/ResumeEditor.vue`

- 独立于 MainLayout：自有顶栏 `h-14 md:h-16`（返回、可内联编辑的标题、保存状态指示、编辑/AI 分段切换 pill、预览/导出）。
- 保存状态指示：`text-amber-500`（保存中）/`text-red-500`（失败）/`text-zinc-500` + `emerald-500` 图标（已保存）。
- 编辑模式：`ModuleSidebar`（模块导航，移动端横置顶部）+ `ResumeFormPanel`（表单区）+ 右侧 A4 预览，之间是一条 1px 分隔线（`cursor-col-resize w-4` 命中区，宽度可拖、悬停变色、两端淡出，无可见把手）。
- AI 模式：`ResumeAiChatPanel` 白底对话面板接管主区。
- 编辑器内允许大量精细化样式（自绘阴影、`absolute` 微调），业务页面不模仿。

### 4.3 管理后台 — `admin/AdminShell.vue`

后台挂在工作区外壳内，**不再自建一套视觉**：二级导航与应用侧栏同一套扁平行，选中态也用浅灰底，不用黑底白字（黑底留给主按钮）。

- 容器 `max-w-7xl mx-auto flex gap-8 px-4 py-6 sm:px-6 lg:py-8`。
- 二级导航：`hidden w-44 shrink-0 lg:block` + `sticky top-6`，**不套白卡**（无 border / shadow / 圆角容器），直接平铺。
  - 项：`h-8 rounded-md px-2.5 text-[13.5px]`，选中 `bg-zinc-200/60 font-semibold text-zinc-900`，未选中 `text-zinc-600 hover:bg-zinc-200/40 hover:text-zinc-900`；图标 `h-3.5 w-3.5`。
  - 分组标题：`text-xs font-medium tracking-wider text-zinc-400`，右侧 `ChevronDown` 折叠；**默认全展开**（只有 4 组，收起后侧栏会空掉一大片）。
- 窄屏（<lg）：二级导航降级为横向滚动 chips（`h-8 rounded-lg`），与信息库的分类 chips 同一套。
- 页头：`text-[20px] font-semibold tracking-tight`（与内容页同档）+ `text-[12.5px] text-zinc-500` 说明；**不要**再加全大写宽字距的英文小标签（如 `VitaFlow Admin`），那是独立站点的装饰，和工作区其它页面并列时显得突兀。
- 内容卡片：`rounded-xl border border-zinc-200 bg-white p-4 sm:p-5`，**静态卡片不加 `shadow-sm`**（与工作区卡片一致）；弹窗才用 `rounded-2xl shadow-wb-popup`。
- 元信息最小字号 `text-xs`（12px），不要再出现 `text-[10px]` / `text-[11px]`。

### 4.4 内容页 — `WorkspacePage` 内的长列表页（信息库等）

- 容器：`mx-auto w-full max-w-5xl px-4 py-6 sm:px-8 sm:py-8`（比公开页 `max-w-7xl` 窄，读起来集中），底色 `WorkspacePage background="muted"`。
- 头部：图标 + 标题 `text-[20px] font-semibold tracking-tight text-zinc-900`，说明 `text-[12.5px] leading-relaxed text-zinc-500 max-w-2xl`；右侧操作按钮与标题同基线（`flex flex-wrap items-start justify-between gap-3`）。
- 筛选区：搜索框 + 分类 chips 同属一块，不与卡片网格混排；结果计数用 `text-[12px] text-zinc-400` 贴右侧（`sm` 以上显示）。
- 列表：见 §3.6；分页只在 `totalPages > 1` 时出现，`text-[12.5px] text-zinc-500`，按钮 `rounded-md px-2 py-1 hover:bg-zinc-200/60 disabled:opacity-40`。
- 移动端（<640px）：卡片单列，chips 横向滚动且允许被裁切，但**必须挂 `v-scroll-hint`**：两端按「是否还能滚」显示渐隐与箭头，滚轮或点击都能翻到。纯 CSS 方案试过不可行。头部按钮换行到标题下方。

### 4.5 新页面开发 checklist

- [ ] 外层容器是否 `max-w-7xl mx-auto px-4 sm:px-6`？
- [ ] 是否复用 MainLayout（或确有理由独立如编辑器）？
- [ ] 页面底色遵循 body 默认，未另设背景？
- [ ] 所有灰阶是 zinc？语义色符合 2.1 表？
- [ ] 弹窗走 ConfirmDialog 模式 / 复杂控件来自 ui/？
- [ ] toast 用 showGlobalToast？
- [ ] 移动端（<640px）检查过：导航可用、卡片不溢出、弹窗不超屏？
- [ ] 列表页：空态、骨架屏、分页三件套齐了？搜索/筛选有防抖（≥260ms）且参数真正下发给后端？
- [ ] 图标 lucide、默认 `h-4 w-4`？
- [ ] z-index 落在约定档位？

---

## 5. 存量改造项

> 文档即目标态。2026-11 那轮改造把下面十项里的九项勾销了，**只留下还没做完的一项**；已完成项压缩成一段索引，过程不再记（要追溯用 `git log`）。

| # | 位置 | 现状 | 目标 | 状态 |
|---|---|---|---|---|
| 6 | 任意字号值 | 大量 `text-[14px]`（与 `text-sm` 等价）、`text-[16px]` 等；另有 4 处 <12px 存量：`ResumeCard` 的徽标与时间戳（10 / 10.5px）、`AiLoading`（11px）、`DateTimePicker`（11px） | 按 §1 字号阶梯（20 / 15 / 14 / 13.5 / 13 / 12），业务 UI 底线 12px | 阶梯已定稿；小字号存量遇改即换，不专项清理 |

**已完成（2026-11）**：删除 v4 不读取的 `tailwind.config.js` 与死配置 · 全库 `gray-*` 换 `zinc-*` · 六个手写弹窗外壳统一到 `AppDialog` · 删掉空壳 `ui/dialog/Dialog.vue` · 表单控件高度统一 `h-10` · `body` 背景改中性 `#f7f7f8`（后并入 §6 的 token 层）· 工作区外壳扁平化（选中只留浅灰底、图标单色、静态无阴影、圆角按阶梯分层）· `chat-markdown` 列表符号与缩进修复 · 管理后台外壳重写（扁平二级导航、卡片去阴影、标题 20px）。

> 附带修复（审计 ticket 1~11 新增/重写组件时发现）：`ResumeAiChatPanel` 与 `ResumeList` 各自内造 toast → 统一 `showGlobalToast`；AI 图片灯箱 `z-[9999]` → 弹窗档 `z-modal`；`PointsAdjustModal` 主按钮 blue-600 → zinc-900（黑主蓝辅）、输入聚焦蓝环 → zinc。

---

## 6. WorkBuddy 对齐层

外部参考：`docs/design/workbuddy-visual-reference.md`（桌面端拆解，含证据与未确认项）。

**定位**：布局、栅格、信息密度、字号阶梯全部沿用本项目既有约定；这一层只调「配色冷暖、字体、组件质感、动效节奏」。之所以能做得很轻，是因为两者本来就同源——近黑主操作色、扁平优先、焦点靠加深描边、圆角阶梯 6/8/12/16/24，几乎一致。差异主要在灰阶色温（本项目偏蓝，WorkBuddy 纯中性）和动效时长（本项目 150ms，WorkBuddy 100ms）。

### 6.1 落点

| 层 | 位置 | 内容 |
| --- | --- | --- |
| token | `src/styles/wb-theme.css` | `--wb-*` 色板/语义/尺度、窗口与骨架尺寸、`--shadow-wb-popup`；`@theme inline` 生成 `bg-wb-*` / `text-wb-*` / `shadow-wb-*` / `ease-wb-*` 等工具类 |
| 主题覆盖 | `src/styles/index.css` 的 `@theme` | `--font-sans` / `--font-mono` 引用 `--wb-font-*`（逐字对齐 WorkBuddy 系统栈）、zinc 灰阶中性化 |
| 共享组件 | `ui/button/Button.vue`、`ui/input/Input.vue`、`ui/dialog/AppDialog.vue` | 按 WorkBuddy 的组件配方改类名，API 不变 |
| 动效 | `wb-theme.css` 的 `--default-transition-duration: 100ms` + `ResumeAiChatPanel.vue` | 没写 `duration-*` 的过渡一律 100ms；面板/淡入显式写 `duration-150`；消息入场 `.32s cubic-bezier(.34,1.56,.64,1)` |

### 6.2 写新 UI 时照这个来

1. **主操作**：优先用 `<Button>`（默认档就是近黑）。内联时 `bg-zinc-900 hover:bg-zinc-800` 与 `bg-black/90 hover:bg-black/75` 等价可用（`zinc-900` 现已中性化为 `#171717`，与 WorkBuddy 的 `#000000e6` 同档）。主操作**不要**用 `blue-600`。
2. **过渡**：不写 `transition-all`——按实际变化选 `transition-colors` / `transition-transform` / `transition-opacity`，混合动才用 `transition`；宽度动画（进度条、预览缩放）显式写 `transition-[width]`。时长只有两档：交互反馈默认 100ms（`--default-transition-duration` 已兜底，不必每个类都写），状态展开/淡入写 `duration-150`，进度条 `duration-300`。**只有消息入场允许回弹**，其余一律不弹。**浮层入场不要手写 transition**：用 `.wb-anim-scrim`（遮罩）/ `.wb-anim-panel`（模态）/ `.wb-anim-popover`（下拉、气泡）/ `.wb-anim-rise`（就地展开）/ `.wb-anim-drawer-*`（抽屉），它们已按档位定好位移与曲线；`animate-in` / `zoom-in-95` 这套来自未安装的 `tailwindcss-animate`，写了也不生效，审计会直接判失败。
3. **焦点**：靠 `focus:border-zinc-900` 加深描边，不写 `ring-*`、不加发光环。
4. **阴影与浮动**：静态内容（卡片、行、列表）**不加阴影**，边界只靠 `border-zinc-200` / `ring-1 ring-zinc-200/70`；浮层按「离用户多近」选档——下拉/气泡 `shadow-wb-dropdown`、模态 `shadow-wb-dialog`、小模态 `shadow-wb-dialog-md`、抽屉 `shadow-wb-drawer`、toast `shadow-wb-elevated`、静态纸面 `shadow-wb-card`，`shadow-wb-popup` 只作存量兜底。它们都是两段小半径叠出来的轻投影，比 `shadow-xl` 弱得多。hover 只改描边（`hover:border-zinc-300` / `hover:ring-zinc-300`），**不做 `hover:-translate-y-*` 上浮**，也不加 `hover:shadow-*`（卡片悬停浮起请用 `shadow-wb-card-hover`，且只在确有拖拽/拾取语义时）。
5. **灰阶**：只用 `zinc-*`（值已中性化）。不要再写 `#f7f8fb`、`#111827`、`#e4e4e7` 这类带蓝调的旧 hex。
6. **按下反馈**：按钮已带 `active:scale-[.97]`，新组件沿用同一幅度，不要用 `.95` 那种明显位移。

### 6.3 明确不做

- 不引入 TDesign，也不复制 WorkBuddy 的 `t-*` 类名。
- 不移植窗口层（`titleBarOverlay`、`vibrancy:'under-window'`）——本项目是 Web，没有原生窗口；`--wb-titlebar-height` 等变量只作参考值存在，不驱动布局。
- 不改页面骨架、栅格与信息密度；字号阶梯仍按 §1。

## 7. 规范覆盖清单（全部收口）

样式（颜色/圆角/阴影/层级）、字体、动效、间距密度、主题这六层已先行成文。2026-11-15 把下表原先「凭感觉」的八项维度逐项补齐，**清单已清空**；下表保留每项收口结论，供写新界面时反查：

| 维度 | 收口结论 | 备注 |
| --- | --- | --- |
| ~~**暗色模式**~~ | ✅ 已收口：`data-theme` 单开关 + 中性阶变量翻转，日间像素零回归 | — |
| ~~**命中区**~~ | ✅ 已收口：`hit-area` 把 20×20 图标按钮的有效命中区外扩到 24×28，相邻按钮相切不重叠 | — |
| ~~**图标尺寸**~~ | ✅ 已收口：按角色分 4 档 + 描边两档，越档只剩品牌 logo | — |
| ~~**滚动**~~ | ✅ 已收口：`scrollbar-gutter: stable` + 全站细条 + `overscroll-behavior: contain` | — |
| ~~**文本溢出**~~ | ✅ 已收口：真截断必须给出口（气泡优先于 `title`，不并用）；信息摘要走 `toPlainText` 剥富文本 | — |
| ~~**响应式**~~ | ✅ 已收口：5 视口 × 11 路由无页面横滚、无横向不可达控件；分页移出横滚区，统计卡改用容器查询 | — |
| ~~**内容行宽**~~ | ✅ 已核查：容器已收住，最宽 58 汉字/行；给出 `em` 而非 `ch` 的限宽规则与基线 | — |
| ~~**拖拽与选区**~~ | ✅ 已收口：全局 `:where` 基线让控件不可选、正文仍可选；拖拽收尾补 `buttons===0` 与 `blur` 兜底 | — |
| ~~**全站字体栈**~~ | ✅ 已收口：`--wb-font-*` 单一来源逐字对齐 WorkBuddy，移除死声明 `Inter`，CDP 落字与对照组一致 | — |
| ~~**分组行层级**~~ | ✅ 已收口：标题独占一行无图标、图标下放条目；三级轨 20/40/48 后已修正为 20/40 | — |
| ~~**侧栏条目对齐与会话折叠**~~ | ✅ 已收口：所有条目文字同落 40 轨、父子时间戳右缘对齐；>5 条对话折到「查看更多 (N)」，激活会话不被藏掉 | — |
| ~~**全站 tooltip**~~ | ✅ 已收口：全局委托接管 150+ 处原生 `title`，深灰气泡 `#404040` + 白字 13/18 + 圆角 12 + 10×5 三角；静态保留 `title`，仅悬停期间临时摘除 | — |
| ~~**浮层动效与阴影分级**~~ | ✅ 已收口：阴影从 1 档拆成 8 档、遮罩与面板分开入场、`prefers-reduced-motion` 退化；清掉 5 个文件里的死动画类名（`tailwindcss-animate` 从未安装） | — |
| ~~**服务商接入交互**~~ | ✅ 已收口：五个弹窗收成一张卡（身份/密钥/模型芯片/端点/高级 + 保存·取消·复制·移除），草稿一次提交；顺带修掉「编辑服务商必定 422」的旧 schema bug | — |
| ~~**接入链路与 magpie 对齐**~~ | ✅ 已收口：端点提到模型之前；未保存即可拉上游列表（用卡片里填的地址与密钥）；保存合成一次写盘（服务商 + 模型增删改），引用保护在写盘前拦 409 | — |
| ~~**服务商列表密度**~~ | ✅ 已收口：每张卡收成一行摘要（域名 · 子项数 · 前三个子项名 + 余额/用量），点开才展开成表单，一次只开一张；收起/切换前确认丢弃草稿，保存后自动收起 | — |
| ~~**接入卡用词与字段归位**~~ | ✅ 已收口：「密钥」不再叫「账号」；子项标签页写「已勾选 / 所有模型」；拉列表即带回 models.dev 资料并覆盖手填；「高级」折叠删除，套餐用量凭证只在对应厂商出现且字段名按各家叫法；单模型连通测试移除 | — |
| ~~**模型策略改按模型扣点**~~ | ✅ 已收口：`model_ref` 唯一（0041 迁移合并历史重复行），定价表按目录自动成行，行内填起扣/输入/输出 + 上架/默认，整表一次写盘；顺带修掉「非默认模型的自定义价格不生效」 | — |
| ~~**火山方舟按套餐分地址**~~ | ✅ 已收口：接入卡多一行「套餐」三档，点了直接换 Base URL（Coding `/api/coding/v3`、Agent `/api/plan/v3`、按量 `/api/v3`）；云账号密钥改为按厂商渲染，按量付费也可见并在提示里说明用不上 | — |
| ~~**历史消息条数随定价表后的落点**~~ | ✅ 已收口：位置保持折叠在「更多」，但新行初始值改取后端 `defaults.context_messages`（不再硬编码 12，否则 env 改了对已保存行永久失效）；清空或越界在提交前拦成带行名的中文提示 | — |
| ~~**用户端接入改成选出来**~~ | ✅ 已收口：服务商 8 家 chip 带出名称与地址、火山三档套餐、`获取模型列表` 挑一个就把上下文/输出/多模态填好；预设与套餐抽到 `@/utils/modelProviders` 两边共用；新增 `POST /user-ai/models/remote-models`（不落盘、SSRF 双校验） | — |
| ~~**推理强度两侧一致且用英文档位**~~ | ✅ 已收口：后台模型资料补「推理强度」一格；8 个档位逐字对齐 magpie 的 `EFFORT_ORDER`（新增 `max`）；目录存 `reasoningEffort`，ai-service 每轮读它作 `thinkingLevel`；选档位自动点亮 `reasoning`，避免被 pi 夹回 `off` | — |
| ~~**文案减法：让结构自己解释**~~ | ✅ 已收口：全站删掉约 60 处区块描述句、教学段落、slogan 与英文 eyebrow；「删了就不懂」的 14 条改为标题/标签旁 `FieldTip`；两套收法（进 tooltip / 进控件）成文进 §3.10；破坏性确认与状态后果一句未动 | 营销页（`home/*`）按内容保留 |
| ~~**导出下拉与 JSON 快照**~~ | ✅ 已收口：新增 `ui/dropdown/ActionMenu.vue` 承载 PDF/JSON 两项；遮罩只给 PDF、JSON 只在按钮转圈；中文文件名走 `filename*` + `resume.json` 兜底；`request.ts` 改按 `responseType === "blob"` 放行，修掉「JSON 导出静默下空文件」 | — |

**技术债清账**（两笔都在用户放宽「布局不动」前提之后才动）：

| 债 | 状态 | 结论 |
|---|---|---|
| chips 条横滚提示 | ✅ 已解决 | `v-scroll-hint`：JS 判断滚到底 + `mask-image` 渐隐 + 可点箭头 + 滚轮映射，暗色自动适配 |
| 编辑器 800×600 三栏挤压 | ✅ 已解决 | 按主区实宽 900px 切单栏 + 底部三档切换；1280 以上仍保持原三栏 |

两笔都需要 JS 或布局调整，此前一直按约束只记录、不实施。
