<script setup lang="ts">
import { computed, ref } from "vue"
import { RouterLink, useRoute } from "vue-router"
import {
  Bot,
  CheckCircle2,
  CircleHelp,
  Command,
  Database,
  Download,
  FileText,
  History,
  KeyRound,
  LayoutTemplate,
  LifeBuoy,
  LockKeyhole,
  MessageSquare,
  Palette,
  Search,
  Sparkles,
  X,
} from "lucide-vue-next"
import WorkspacePage from "@/components/workspace/WorkspacePage.vue"
import FlowPointIcon from "@/components/ui/FlowPointIcon.vue"
import Button from "@/components/ui/button/Button.vue"

type HelpTopic = {
  id: string
  title: string
  description: string
  icon: any
  accent: string
  steps: string[]
}

const route = useRoute()
const inWorkspace = computed(() => route.path.startsWith("/workspace"))
const activeTopicId = ref("start")
const searchQuery = ref("")

const quickStartActions = computed(() =>
  inWorkspace.value
    ? [
        {
          title: "选择模板",
          description: "从模板开始创建或导入简历",
          to: "/workspace/templates",
          icon: LayoutTemplate,
          primary: true,
        },
        {
          title: "信息库",
          description: "沉淀可复用的经历与头像素材",
          to: "/workspace/info",
          icon: Database,
          primary: false,
        },
        {
          title: "模型与技能",
          description: "配置 0 点数自带模型或自定义技能",
          to: "/workspace/settings",
          icon: KeyRound,
          primary: false,
        },
        {
          title: "提交反馈",
          description: "遇到问题时查看处理进度",
          to: "/workspace/profile?tab=feedback",
          icon: MessageSquare,
          primary: false,
        },
      ]
    : [
        {
          title: "浏览模板中心",
          description: "预览全部专业排版模板",
          to: "/templates",
          icon: LayoutTemplate,
          primary: true,
        },
        {
          title: "登录 / 注册账号",
          description: "进入工作区开始制作简历",
          to: "/login",
          icon: LockKeyhole,
          primary: false,
        },
      ],
)

const topics: HelpTopic[] = [
  {
    id: "start",
    title: "快速开始",
    description: "适合第一次使用 ResumeFlow 的用户，从模板、导入或对话开始你的第一份简历。",
    icon: Sparkles,
    accent: "bg-zinc-950 text-white",
    steps: [
      "在工作区首页可以直接输入经历开始创建，或选择已有简历发起 /诊断、/JD匹配、/翻译 等任务。",
      "进入「模板中心」选择与你岗位匹配的模板，支持空白新建、岗位起手式，或上传 PDF、Word、文本、图片、JSON 导入。",
      "进入编辑器后，左侧可在「对话（Flow Agent）」与「表单」之间自由切换，右侧实时呈现 A4 排版预览。",
      "确认内容与页数无误后，可一键导出 PDF、备份 JSON，或生成公开只读分享链接。",
    ],
  },
  {
    id: "ai",
    title: "Flow Agent 对话",
    description: "编辑页左侧的 Flow Agent 是 AI 协同入口，支持自然语言改简历与 6 大快捷指令。",
    icon: Bot,
    accent: "bg-violet-50 text-violet-700 ring-1 ring-violet-100",
    steps: [
      "在输入框键入 / 可唤出 6 个真实快捷指令：/诊断（逐项体检打分）、/JD匹配（对照岗位 JD 定制优化）、/重写经历（用 STAR 法则打磨单段经历）、/润色（整份语言与量化增强）、/翻译（中英互译）、/开场白（生成投递打招呼话术）。",
      "使用 /JD匹配 时，若经历缺口较大，Agent 会先弹出补充信息框逐条询问，避免凭空编造经历。",
      "支持上传简历截图或 JD 图片（选择带「识图」标记的模型），Agent 会结合图像内容精准补充或修改模块。",
      "点击「应用」前，可随时通过「另存为新简历」保留原简历不变，特别适合针对不同岗位定制多份版本。",
    ],
  },
  {
    id: "review",
    title: "审阅台与版本历史",
    description: "AI 的每一处改写都不会静默覆盖你的简历，所有关键节点均可安全回退。",
    icon: History,
    accent: "bg-blue-50 text-blue-700 ring-1 ring-blue-100",
    steps: [
      "AI 生成修改提案后，右侧预览顶部会提示「正在预览 AI 建议（尚未写入简历）」，点击「审阅」可进入逐条对比的审阅台。",
      "在审阅台你可以按条勾选或取消每处改动，也可以直接在预览结果上微调文案，确认后只应用你选中的部分。",
      "应用 AI 改动或恢复历史版本前，系统都会自动备份当前版本；你也可以在顶栏「版本」中随时手动存档（手动存档永久保留，自动备份最多保留 50 份）。",
      "编辑器内的常规手工改动同样支持 Ctrl+Z / Ctrl+Y 撤销与重做（焦点在输入框或对话框内时不会抢占文本撤销）。",
    ],
  },
  {
    id: "info",
    title: "信息库与头像库",
    description: "把经历拆成原子事实沉淀在信息库中，不同岗位简历按需组合复用。",
    icon: Database,
    accent: "bg-teal-50 text-teal-700 ring-1 ring-teal-100",
    steps: [
      "进入左侧「信息库」，可点击「从简历提取」把现有简历拆分为可复用的工作、项目、技能与奖项卡片，也可以手动新增。",
      "可勾选多条卡片一次批量导入到任意目标简历（单次最多 20 条），并选择留在信息库继续挑选或立即前往编辑。",
      "在 Flow Agent 对话中，AI 可以直接检索你的信息库，帮你从过往经历里挑出与目标 JD 最匹配的项目写入当前简历。",
      "「头像库」保存你上传过的证件照，可在多份简历间一键切换；JSON 导出不包含头像文件，换设备后在头像库重选即可。",
    ],
  },
  {
    id: "byok",
    title: "自带模型（BYOK）与技能",
    description: "接入你自己的 OpenAI 兼容模型实现简历对话 0 点数消耗，并用自定义技能定制 AI 风格。",
    icon: KeyRound,
    accent: "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-100",
    steps: [
      "进入「模型与技能」，点击「添加模型」，选择预设服务商（如 DeepSeek、Moonshot、火山方舟等）或填写自定义 Base URL 与 API Key。",
      "点击「获取模型列表」可自动带出模型名、上下文长度与识图能力，再点「测试连接」验证连通性。",
      "将已启用的自带模型设为默认后，回到编辑器对话即可直接使用，简历对话消耗 0 Flow Points；密钥以密文保存在服务端，可随时一键清除全部密钥。",
      "在「自定义技能」中可手动编写规则或上传 SKILL.md / ZIP 技能包，启用后会自动约束 Agent 的改写语气与规范。",
    ],
  },
  {
    id: "template",
    title: "模板与样式微调",
    description: "12 套专业模板实时切换，字号、行高、页边距与模块间距精细可控。",
    icon: Palette,
    accent: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-100",
    steps: [
      "在编辑页顶栏点击「模板」可即时切换 12 套版式，切换支持撤销回退。",
      "点击「样式」抽屉可调整主题色、4 种预设字体、字号（px）、行高（1.0–2.5 倍）和页边距（mm）。",
      "预览工具栏会实时展示总页数（如「共 1 页」），内容略微溢出第二页时，可优先精简描述或适度收紧行高与页边距。",
      "左侧表单支持拖拽排序模块、隐藏暂不需要的模块，以及自定义模块标题和新增个性化模块。",
    ],
  },
  {
    id: "export",
    title: "导出与公开分享",
    description: "导出与预览一致的高清 PDF、可迁移的 JSON，或可控有效期的公开只读链接。",
    icon: Download,
    accent: "bg-amber-50 text-amber-700 ring-1 ring-amber-100",
    steps: [
      "PDF 适合正式投递和打印；JSON 是完整结构化快照，用于本地备份或迁移，重新导入不消耗点数。",
      "点击「分享」可开启公开只读链接，支持自定义短链后缀、设置有效期，以及一键开启「敏感信息脱敏」（隐藏姓名、电话、邮箱、头像等）。",
      "开启分享后可单独复制纯链接，也可一键复制礼貌的推荐话术；重新生成链接会使旧链接立即失效。",
      "访客打开公开分享页支持缩放查看、点击简历中的邮箱/GitHub/主页链接，以及直接打印或另存为 PDF。",
    ],
  },
  {
    id: "points",
    title: "Flow Points 计费",
    description: "了解平台模型计费规则、兑换码充值与零点数 BYOK 方案。",
    icon: FlowPointIcon,
    accent: "bg-cyan-50 text-cyan-700 ring-1 ring-cyan-100",
    steps: [
      "进入「Flow Points」页面可查看当前余额、累计获得/消耗、各功能扣点规则以及平台对话模型单价对照表。",
      "平台模型对话按所选模型的单次基础费与输入/输出 Tokens 费率综合计费，在编辑器选择模型时即可看到对应费率。",
      "支持在 Flow Points 页面输入兑换码充值，成功后余额立即刷新；你也可以通过配置自带模型（BYOK）让简历对话 0 点数消耗。",
      "可在「调用记录」与「消费明细」中按任务类型筛选每次调用的模型、Tokens 与扣点详情。",
    ],
  },
  {
    id: "account",
    title: "账号、登录与安全",
    description: "邮箱密码登录、验证码排查、资料维护与站内问题反馈。",
    icon: LockKeyhole,
    accent: "bg-rose-50 text-rose-700 ring-1 ring-rose-100",
    steps: [
      "日常登录使用「邮箱 + 密码」；邮箱验证码仅在「注册新账号」和「找回 / 重置密码」时发送。",
      "登录态失效时系统会自动跳转回登录页，重新登录后可自动回到你刚才正在访问的页面。",
      "在「个人资料」中可修改用户名与密码，也可以提交意见反馈并查看管理员回复。",
      "使用公共设备后建议主动退出登录，并在分享简历前按需开启敏感信息脱敏。",
    ],
  },
]

const faqs = [
  {
    question: "注册或找回密码时收不到邮箱验证码怎么办？",
    answer: "1）确认邮箱地址拼写无误，且不要带有前后空格；2）检查邮箱的垃圾邮件 / 广告邮件文件夹，并将发件地址加入白名单；3）若短时间内频繁请求被限流，请等待 60 秒后重试；4）如仍无法收到，请切换常用邮箱或联系站点管理员检查邮件服务配置。",
  },
  {
    question: "为什么点击 AI 指令后，简历预览变了但导出的还是旧内容？",
    answer: "AI 生成修改后默认处于「预览待确认」状态（预览区顶部会有提示横幅），尚未真正写入简历。你需要点击「应用」或进入审阅台勾选保存，写入成功后再导出 PDF。",
  },
  {
    question: "如何不消耗 Flow Points 使用 AI 对话？",
    answer: "前往左侧「模型与技能」添加你自己的 OpenAI 兼容模型（如 DeepSeek、Kimi、OpenAI 等）并设为默认即可。简历对话使用自带模型消耗 0 Flow Points；简历文件导入等一次性任务仍走平台模型。",
  },
  {
    question: "导入 PDF / Word 后部分排版或字段不准确怎么办？",
    answer: "解析引擎会尽量还原简历结构，但多栏或复杂图片简历建议先核对基本信息、时间线与项目亮点，再通过左侧 Flow Agent 使用 /润色 或 /重写经历 快速整理。",
  },
  {
    question: "公开分享链接发出去后还能撤销或隐藏手机号吗？",
    answer: "可以。随时在编辑器打开「分享」，可开启「敏感信息脱敏」即时隐藏个人隐私，或点击「重置链接」/ 关闭开关，原链接会立即失效。",
  },
  {
    question: "AI 修改了我的简历，想退回之前的版本怎么办？",
    answer: "每次应用 AI 建议或恢复版本前，系统都会自动存一份备份快照。点击编辑器顶栏「版本」，选择修改前的版本即可预览差异并一键恢复。",
  },
]

const normalizedQuery = computed(() => searchQuery.value.trim().toLowerCase())

const filteredTopics = computed(() => {
  const q = normalizedQuery.value
  if (!q) return topics
  return topics.filter(
    (topic) =>
      topic.title.toLowerCase().includes(q) ||
      topic.description.toLowerCase().includes(q) ||
      topic.steps.some((step) => step.toLowerCase().includes(q)),
  )
})

const filteredFaqs = computed(() => {
  const q = normalizedQuery.value
  if (!q) return faqs
  return faqs.filter(
    (item) => item.question.toLowerCase().includes(q) || item.answer.toLowerCase().includes(q),
  )
})

const activeTopic = computed(() => {
  const pool = filteredTopics.value.length ? filteredTopics.value : topics
  return pool.find((item) => item.id === activeTopicId.value) || pool[0]
})
</script>

<template>
  <component :is="inWorkspace ? WorkspacePage : 'div'">
    <div>
      <main class="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:py-10">
        <section class="border-b border-zinc-200 pb-8 lg:pb-10">
          <div class="grid gap-8 lg:gap-10 lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
            <div class="flex flex-col lg:pr-4">
              <div>
                <p class="mb-1.5 sm:mb-2 text-xs font-semibold uppercase tracking-[0.15em] sm:tracking-[0.18em] text-zinc-400">Help Center</p>
                <h1 class="text-2xl sm:text-3xl font-semibold text-zinc-950 tracking-tight">帮助中心</h1>
                <p class="mt-1.5 sm:mt-2 text-xs sm:text-sm text-zinc-500 leading-relaxed">
                  查阅 ResumeFlow 全流程指南与常见问题，或直接搜索关键词定位解决方案。
                </p>
              </div>

              <!-- 实时关键词搜索 -->
              <div class="mt-5 relative max-w-xl">
                <Search class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
                <input
                  v-model="searchQuery"
                  type="text"
                  placeholder="搜索关键词，例如：/JD匹配、验证码、BYOK、脱敏、版本恢复…"
                  aria-label="搜索帮助文档"
                  class="h-11 w-full rounded-lg border border-zinc-200 bg-white pl-10 pr-9 text-sm text-zinc-900 outline-none transition-colors placeholder:text-zinc-400 focus:border-zinc-900 focus:ring-1 focus:ring-zinc-900"
                />
                <button
                  v-if="searchQuery"
                  type="button"
                  aria-label="清空搜索"
                  class="absolute right-2.5 top-1/2 grid h-6 w-6 -translate-y-1/2 place-items-center rounded text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
                  @click="searchQuery = ''"
                >
                  <X class="h-3.5 w-3.5" />
                </button>
              </div>
              <p v-if="normalizedQuery" class="mt-2 text-xs text-zinc-500">
                找到 {{ filteredTopics.length }} 个相关主题、{{ filteredFaqs.length }} 条常见问题
              </p>

              <div class="mt-6">
                <h2 class="mb-2.5 flex items-center gap-2.5 text-base font-semibold text-zinc-900">
                  <span class="h-4 w-1.5 rounded-full bg-zinc-800"></span>
                  关于 ResumeFlow
                </h2>
                <p class="text-sm leading-relaxed text-zinc-600">
                  ResumeFlow 简历流是一款面向求职者的智能简历平台，将可控的 AI 协作审阅、原子化信息库、自带模型（BYOK）与实时所见即所得排版结合在一起，让你把精力聚焦在经历本身，而非反复调格式。
                </p>
              </div>
            </div>

            <aside class="hidden select-none lg:block relative w-full rounded-xl border border-zinc-200 bg-white p-5">
              <div class="mb-4 flex items-center justify-between px-1">
                <div class="flex items-center gap-2">
                  <div class="flex h-8 w-8 items-center justify-center rounded-lg bg-zinc-100 text-zinc-900">
                    <Command class="h-4 w-4" />
                  </div>
                  <h3 class="text-sm font-semibold tracking-tight text-zinc-900">快捷入口</h3>
                </div>
                <span class="text-xs font-bold uppercase tracking-[0.2em] text-zinc-400">Shortcuts</span>
              </div>

              <div class="flex flex-col gap-1.5">
                <RouterLink
                  v-for="action in quickStartActions"
                  :key="action.title"
                  :to="action.to"
                  class="group flex items-center gap-3.5 rounded-xl p-2.5 transition-colors hover:bg-wb-hover"
                >
                  <span
                    class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg transition-colors"
                    :class="action.primary ? 'bg-zinc-900 text-white' : 'bg-white border border-zinc-200 text-zinc-500 group-hover:border-zinc-300 group-hover:text-zinc-900'"
                  >
                    <component :is="action.icon" class="h-4 w-4" />
                  </span>
                  <span class="min-w-0 flex-1">
                    <span class="block text-[13.5px] font-medium text-zinc-900">{{ action.title }}</span>
                    <span class="block truncate text-xs text-zinc-500 mt-0.5">{{ action.description }}</span>
                  </span>
                </RouterLink>
              </div>
            </aside>
          </div>
        </section>

        <!-- 主题指南 -->
        <section v-if="filteredTopics.length" class="mt-8 grid gap-6 lg:grid-cols-[260px_minmax(0,1fr)]">
          <nav v-scroll-hint class="flex overflow-x-auto gap-2 lg:flex-col lg:rounded-xl lg:border lg:border-zinc-200 lg:bg-white lg:p-3 lg:sticky lg:top-24 lg:self-start scrollbar-hide pb-2 lg:pb-3 -mx-4 px-4 sm:mx-0 sm:px-0">
            <button
              v-for="topic in filteredTopics"
              :key="topic.id"
              type="button"
              class="flex shrink-0 lg:w-full items-center gap-2 lg:gap-2.5 rounded-full lg:rounded-lg px-4 lg:px-3 py-2 lg:py-2.5 text-left text-sm font-medium transition"
              :class="activeTopic.id === topic.id ? 'bg-zinc-950 text-white' : 'bg-zinc-100 lg:bg-transparent text-zinc-600 hover:bg-zinc-200 lg:hover:bg-zinc-100 hover:text-zinc-950'"
              @click="activeTopicId = topic.id"
            >
              <component :is="topic.icon" class="h-4 w-4 shrink-0" />
              <span>{{ topic.title }}</span>
            </button>
          </nav>

          <article class="overflow-hidden rounded-xl border border-zinc-200 bg-white">
            <header class="border-b border-zinc-100 p-5 sm:p-7">
              <div class="flex flex-row items-start justify-between gap-4 sm:gap-5">
                <div>
                  <p class="text-xs font-semibold uppercase tracking-[0.18em] text-zinc-400">Guide</p>
                  <h2 class="mt-1.5 text-2xl font-semibold tracking-tight text-zinc-950">{{ activeTopic.title }}</h2>
                  <p class="mt-2 max-w-2xl text-sm leading-6 text-zinc-500">{{ activeTopic.description }}</p>
                </div>
                <span class="flex h-10 w-10 sm:h-11 sm:w-11 shrink-0 items-center justify-center rounded-xl mt-1 sm:mt-0" :class="activeTopic.accent">
                  <component :is="activeTopic.icon" class="h-5 w-5" />
                </span>
              </div>
            </header>

            <div class="p-5 sm:p-7">
              <ol class="space-y-3.5">
                <li
                  v-for="(step, index) in activeTopic.steps"
                  :key="step"
                  class="flex gap-3.5 rounded-xl border border-zinc-100 bg-zinc-50/70 p-4"
                >
                  <span class="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-white text-xs font-semibold text-zinc-700 ring-1 ring-zinc-200">
                    {{ index + 1 }}
                  </span>
                  <p class="text-sm leading-6 text-zinc-600">{{ step }}</p>
                </li>
              </ol>
            </div>
          </article>
        </section>

        <!-- 常见问题 -->
        <section v-if="filteredFaqs.length || !filteredTopics.length" id="faq" class="mt-10">
          <div v-if="filteredFaqs.length" class="mb-5 flex items-end justify-between gap-4">
            <div>
              <p class="text-xs font-semibold uppercase tracking-[0.18em] text-zinc-400">FAQ</p>
              <h2 class="mt-1.5 text-xl font-semibold tracking-tight text-zinc-950">常见问题</h2>
            </div>
            <CircleHelp class="hidden h-5 w-5 text-zinc-300 sm:block" />
          </div>
          <div v-if="filteredFaqs.length" class="grid gap-3 md:grid-cols-2">
            <section
              v-for="item in filteredFaqs"
              :key="item.question"
              class="rounded-xl border border-zinc-200 bg-white p-5"
            >
              <div class="flex items-start gap-3">
                <CheckCircle2 class="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                <div>
                  <h3 class="text-sm font-semibold text-zinc-950">{{ item.question }}</h3>
                  <p class="mt-2 text-sm leading-6 text-zinc-500">{{ item.answer }}</p>
                </div>
              </div>
            </section>
          </div>
          <div v-else-if="!filteredTopics.length" class="rounded-xl border border-dashed border-zinc-200 bg-white py-12 text-center text-sm text-zinc-500">
            没有找到包含「{{ searchQuery }}」的帮助内容，试试搜索「BYOK」「分享」「验证码」或清空关键词。
          </div>
        </section>

        <section class="mt-10 rounded-xl border border-zinc-200 bg-zinc-950 p-6 text-white sm:p-8">
          <div class="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <div class="max-w-2xl">
              <div class="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-zinc-400">
                <LifeBuoy class="h-4 w-4" />
                Support
              </div>
              <h2 class="mt-2.5 text-xl font-semibold tracking-tight">没有找到答案？</h2>
              <p class="mt-1.5 text-sm leading-6 text-zinc-300">
                {{ inWorkspace ? "欢迎提交反馈，管理员处理后可在个人中心直接查看回复。" : "登录后可在个人中心提交问题反馈，我们会尽快回复处理。" }}
              </p>
            </div>
            <RouterLink :to="inWorkspace ? '/workspace/profile?tab=feedback' : '/login?redirect=/workspace/profile?tab=feedback'" class="shrink-0 select-none">
              <Button class="h-10 rounded-lg bg-white px-5 text-zinc-950 hover:bg-zinc-100">
                <MessageSquare class="h-4 w-4 shrink-0" />
                {{ inWorkspace ? "提交反馈" : "登录并反馈" }}
              </Button>
            </RouterLink>
          </div>
        </section>
      </main>
    </div>
  </component>
</template>
