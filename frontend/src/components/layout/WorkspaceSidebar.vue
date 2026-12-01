<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch, type Component } from "vue"
import { RouterLink, useRoute, useRouter } from "vue-router"
import {
  ChevronDown,
  ChevronRight,
  Copy,
  Database,
  Files,
  FileText,
  FolderOpen,
  LayoutDashboard,
  LayoutTemplate,
  MessageSquare,
  MessageSquarePlus,
  MoreHorizontal,
  Pencil,
  Pin,
  Plus,
  Search,
  Settings2,
  Sparkles,
  Trash2,
  X,
} from "lucide-vue-next"
import { formatRelativeTime } from "@/utils/time"
import BrandLogo from "@/components/common/BrandLogo.vue"
import WorkspaceUserMenu from "@/components/layout/WorkspaceUserMenu.vue"
import ConfirmPopover from "@/components/ui/dialog/ConfirmPopover.vue"
import { SIDEBAR_PAGE_SIZE, useResumeStore } from "@/stores/resume"
import { useChatStore } from "@/stores/chat"
import { useUserStore } from "@/stores/user"
import { useWorkspaceBridge } from "@/composables/useWorkspaceBridge"
import { useWorkspaceDrawer } from "@/composables/useWorkspaceDrawer"
import { useWorkspaceCreate, type CreateEntry } from "@/composables/useWorkspaceCreate"
import { showGlobalToast } from "@/utils/toast"
import { newRequestId } from "@/utils/requestId"

// 模板是多根（aside + Teleport + ConfirmPopover）：Vue 不会自动把 attrs 透传到任何一个根，
// 关掉自动继承、在 aside 上显式绑定，否则调用方传的 class/style 会被静默丢弃。
defineOptions({ inheritAttrs: false })

/** 复制中的幂等键（按简历 id）：连点两次不会复制出两份。 */
const duplicateRequestIds = new Map<number, string>()
import type { AiChatSession, AiChatSessionSearchItem } from "@/api/ai"

const route = useRoute()
const router = useRouter()
const store = useResumeStore()
const chatStore = useChatStore()
const user = useUserStore()
const { flushSave } = useWorkspaceBridge()
const { drawerOpen, closeDrawer } = useWorkspaceDrawer()
const { openCreate } = useWorkspaceCreate()

/** 主导航：与「新建简历 / AI 生成」并列的功能入口，管理后台只对管理员可见。 */
const navItems = computed<{ label: string; to: string; icon: Component }[]>(() => {
  const items = [
    { label: "模板中心", to: "/workspace/templates", icon: LayoutTemplate },
    { label: "信息库", to: "/workspace/info", icon: Database },
    { label: "模型与技能", to: "/workspace/settings", icon: Settings2 },
  ]
  if (user.userInfo?.role === "admin") items.push({ label: "管理后台", to: "/workspace/admin", icon: LayoutDashboard })
  return items
})

const loading = ref(false)
const activeId = computed(() => Number(route.params.id) || null)

// 展开的简历集合：支持同时展开多份，切到另一份简历或其对话时不收起其他简历，避免侧栏上下跳跃。
const expandedIds = ref<Set<number>>(new Set())
const creatingSessionFor = ref<number | null>(null)
const editingSessionId = ref<number | null>(null)
const editingTitle = ref("")
const renameInput = ref<HTMLInputElement[] | null>(null)

function isExpanded(resumeId: number) {
  return expandedIds.value.has(resumeId)
}

function setExpanded(resumeId: number, open: boolean) {
  const next = new Set(expandedIds.value)
  if (open) next.add(resumeId)
  else next.delete(resumeId)
  expandedIds.value = next
}

function toggleExpanded(resumeId: number) {
  if (isExpanded(resumeId)) {
    setExpanded(resumeId, false)
    return
  }
  setExpanded(resumeId, true)
  if (!chatStore.isLoaded(resumeId)) void chatStore.fetchSessions(resumeId).catch(() => undefined)
}

// —— 会话折叠 ——
// 与 WorkBuddy 一致：一份简历默认只露出最近 5 条对话，其余折到「查看更多 (N)」。
// 即使同时展开多份简历，每份也只先露 5 条，不会一下子把下面的简历挤出视口。
const SIDEBAR_SESSION_PREVIEW = 5
const sessionOverflow = ref<Record<number, boolean>>({})

// 通过搜索或快捷键落到第 6 条及以后时，直接记住展开态，避免切回前 5 条时列表在鼠标下突然缩回。
watch(
  () => {
    const id = activeId.value
    if (!id) return null
    const list = chatStore.sessions(id)
    const active = chatStore.activeSessionId(id)
    const idx = list.findIndex((item) => item.id === active)
    return idx >= SIDEBAR_SESSION_PREVIEW ? id : null
  },
  (id) => {
    if (id && !sessionOverflow.value[id]) {
      sessionOverflow.value = { ...sessionOverflow.value, [id]: true }
    }
  },
  { immediate: true },
)

type SessionPreview = {
  list: AiChatSession[]
  hidden: number
  expanded: boolean
  canToggle: boolean
}

function buildSessionPreview(resumeId: number): SessionPreview {
  const list = chatStore.sessions(resumeId)
  const active = chatStore.activeSessionId(resumeId)
  const activeIndex = list.findIndex((item) => item.id === active)
  // 正在看的对话若落在折叠段里，强制全展开——不能把用户当前打开的条目藏起来。
  const forceAll = activeIndex >= SIDEBAR_SESSION_PREVIEW
  const expanded = forceAll || Boolean(sessionOverflow.value[resumeId])
  const canToggle = list.length > SIDEBAR_SESSION_PREVIEW && !forceAll
  return {
    list: expanded ? list : list.slice(0, SIDEBAR_SESSION_PREVIEW),
    hidden: expanded ? 0 : list.length - SIDEBAR_SESSION_PREVIEW,
    expanded,
    canToggle,
  }
}

/** 只给展开中的简历算预览，避免几十份简历每帧都做一遍 slice。 */
const sessionPreviews = computed<Record<number, SessionPreview>>(() => {
  const out: Record<number, SessionPreview> = {}
  for (const item of store.resumeList) {
    if (isExpanded(item.id)) out[item.id] = buildSessionPreview(item.id)
  }
  return out
})

function toggleSessionOverflow(resumeId: number) {
  sessionOverflow.value = { ...sessionOverflow.value, [resumeId]: !sessionOverflow.value[resumeId] }
}

function isActiveSession(resumeId: number, sessionId: number) {
  return activeId.value === resumeId && chatStore.activeSessionId(resumeId) === sessionId
}

/** 子级会话选中且可见时，选中信号只给子行；父行仅保留 hover 反馈。收起后子行不可见，父行才承担选中底色。 */
function resumeRowClass(resumeId: number) {
  if (activeId.value !== resumeId) return "text-zinc-700 hover:bg-zinc-200/50"
  if (isExpanded(resumeId) && chatStore.activeSessionId(resumeId)) return "text-zinc-900 hover:bg-zinc-200/50"
  return "bg-zinc-200/60 text-zinc-900"
}

// —— 搜索 ——
// 简历部分在前端过滤（列表本来就在内存里）；会话走后端跨简历搜索，命中标题
// 或任意一条消息内容，这样不用把所有简历的会话都拉下来。
const searchQuery = ref("")
const searchResults = ref<AiChatSessionSearchItem[]>([])
const searchLoading = ref(false)
let searchTimer: number | undefined
let searchSeq = 0

const isSearching = computed(() => searchQuery.value.trim().length > 0)

const matchedResumes = computed(() => {
  const keyword = searchQuery.value.trim().toLowerCase()
  if (!keyword) return []
  return store.resumeList.filter((item) => String(item.title || "").toLowerCase().includes(keyword)).slice(0, 8)
})

watch(searchQuery, (value) => {
  window.clearTimeout(searchTimer)
  const keyword = value.trim()
  if (!keyword) {
    searchSeq += 1
    searchResults.value = []
    searchLoading.value = false
    return
  }
  searchLoading.value = true
  searchTimer = window.setTimeout(async () => {
    const seq = ++searchSeq
    try {
      const items = await chatStore.searchSessions(keyword)
      if (seq === searchSeq) searchResults.value = items
    } catch {
      if (seq === searchSeq) searchResults.value = []
    } finally {
      if (seq === searchSeq) searchLoading.value = false
    }
  }, 260)
})

const pinningId = ref<number | null>(null)

async function togglePin(resumeId: number, session: AiChatSession) {
  if (pinningId.value === session.id) return
  pinningId.value = session.id
  try {
    await chatStore.pinSession(resumeId, session.id, !session.is_pinned)
  } catch {
    showGlobalToast("置顶失败，请重试", "error")
  } finally {
    pinningId.value = null
  }
}

/** 搜索结果跳转：先把目标简历的会话列表拉下来，否则 active 会话会被回退成第一条。 */
async function openSearchSession(item: AiChatSessionSearchItem) {
  if (!chatStore.isLoaded(item.resume_id)) await chatStore.fetchSessions(item.resume_id).catch(() => undefined)
  searchQuery.value = ""
  setExpanded(item.resume_id, true)
  await openSession(item.resume_id, item.id)
}

async function refresh() {
  loading.value = true
  try {
    await store.fetchResumeList(1, SIDEBAR_PAGE_SIZE)
  } catch {
    /* 侧栏加载失败不阻塞主区，下一次切换会重试 */
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  window.addEventListener("keydown", handleSessionShortcut)
  window.addEventListener("keydown", handleEscape)
  await refresh()
  if (activeId.value) await expandActive(activeId.value)
})

onUnmounted(() => {
  window.removeEventListener("keydown", handleSessionShortcut)
  window.removeEventListener("keydown", handleEscape)
  window.clearTimeout(searchTimer)
})

async function expandActive(resumeId: number) {
  setExpanded(resumeId, true)
  if (!chatStore.isLoaded(resumeId)) await chatStore.fetchSessions(resumeId).catch(() => undefined)
}

watch(
  () => route.params.id,
  async (id) => {
    const nextId = Number(id)
    if (!nextId) return
    if (!store.resumeList.some((item) => item.id === nextId)) await refresh()
    await expandActive(nextId)
  },
)

async function openResume(id: number) {
  if (activeId.value === id) {
    searchQuery.value = ""
    toggleExpanded(id)
    return
  }
  await flushSave()
  searchQuery.value = ""
  router.push(`/workspace/${id}`)
}

/** 创建入口统一交给工作区根部的 `ResumeCreateFlow`，这里只负责收起抽屉并发意图。 */
function startCreate(entry: CreateEntry) {
  closeDrawer()
  openCreate(entry)
}

async function goWorkspaceHome() {
  await flushSave()
  closeDrawer()
  router.push("/workspace")
}

async function openSession(resumeId: number, sessionId: number) {
  if (activeId.value === resumeId && chatStore.activeSessionId(resumeId) === sessionId) {
    closeDrawer()
    return
  }
  await flushSave()
  chatStore.setActiveSession(resumeId, sessionId)
  closeDrawer()
  if (activeId.value !== resumeId) router.push(`/workspace/${resumeId}`)
}

async function newSession(resumeId: number) {
  if (creatingSessionFor.value === resumeId) return
  creatingSessionFor.value = resumeId
  try {
    await flushSave()
    await chatStore.createSession(resumeId)
    setExpanded(resumeId, true)
    closeDrawer()
    if (activeId.value !== resumeId) router.push(`/workspace/${resumeId}`)
  } catch {
    showGlobalToast("新建对话失败，请重试", "error")
  } finally {
    creatingSessionFor.value = null
  }
}

// —— 会话快捷键：⌘/Ctrl + Alt + ↑↓ 上下切换，⌘/Ctrl + Alt + N 新对话 ——
// 只作用于当前简历；输入框里不抢键，避免和输入法/文本编辑操作打架。
// 快捷键本身保留，但不再写进 tooltip 文案（按钮上的提示只留动作名）。

function isEditableTarget(target: EventTarget | null) {
  const element = target as HTMLElement | null
  if (!element) return false
  return element.tagName === "INPUT" || element.tagName === "TEXTAREA" || element.isContentEditable
}

function handleSessionShortcut(event: KeyboardEvent) {
  if (!(event.metaKey || event.ctrlKey) || !event.altKey) return
  if (isEditableTarget(event.target)) return
  const resumeId = activeId.value
  if (!resumeId) return

  if (event.key === "ArrowUp" || event.key === "ArrowDown") {
    const list = chatStore.sessions(resumeId)
    if (list.length < 2) return
    event.preventDefault()
    const current = chatStore.activeSessionId(resumeId)
    const index = Math.max(0, list.findIndex((item) => item.id === current))
    const step = event.key === "ArrowDown" ? 1 : -1
    const next = list[(index + step + list.length) % list.length]
    if (next) void openSession(resumeId, next.id)
    return
  }

  if (event.key.toLowerCase() === "n") {
    event.preventDefault()
    void newSession(resumeId)
  }
}

// —— 删除确认：贴着被删的那一行弹出，不跳居中弹窗 ——
type PendingDelete = {
  kind: "session" | "resume"
  resumeId: number
  sessionId?: number
  title: string
  description: string
  anchor: HTMLElement | null
}

const pendingDelete = ref<PendingDelete | null>(null)
const deleteOpen = computed({
  get: () => Boolean(pendingDelete.value),
  set: (value: boolean) => {
    if (!value) pendingDelete.value = null
  },
})

function askRemoveSession(event: MouseEvent, resumeId: number, session: AiChatSession) {
  // 锚到整行而不是删除按钮：鼠标移开后按钮会隐藏，用按钮当锚点会量到 0
  const trigger = event.currentTarget as HTMLElement | null
  const row = trigger?.closest("[data-session-row]") as HTMLElement | null
  pendingDelete.value = {
    kind: "session",
    resumeId,
    sessionId: session.id,
    title: "删除这条对话？",
    description: `「${session.title || "无标题对话"}」里的消息会一并删除，且无法恢复。`,
    anchor: row || trigger,
  }
}

function askRemoveResume(resumeId: number, anchor: HTMLElement | null) {
  const target = store.resumeList.find((item) => item.id === resumeId)
  pendingDelete.value = {
    kind: "resume",
    resumeId,
    title: "删除这份简历？",
    description: `「${target?.title || "无标题简历"}」以及它的所有对话都会被移除，且无法恢复。`,
    anchor,
  }
}

async function confirmDelete() {
  const target = pendingDelete.value
  if (!target) return
  pendingDelete.value = null

  if (target.kind === "session" && target.sessionId) {
    try {
      await chatStore.removeSession(target.resumeId, target.sessionId)
    } catch {
      showGlobalToast("删除对话失败，请重试", "error")
    }
    return
  }

  try {
    // 删的是正在编辑的那份：先把防抖未落库的改动刷掉，再删，避免 404
    if (activeId.value === target.resumeId) await flushSave()
    await store.deleteResume(target.resumeId)
    chatStore.forgetResume(target.resumeId)
    setExpanded(target.resumeId, false)
    if (target.resumeId in sessionOverflow.value) {
      const nextOverflow = { ...sessionOverflow.value }
      delete nextOverflow[target.resumeId]
      sessionOverflow.value = nextOverflow
    }
    if (activeId.value === target.resumeId) await router.push("/workspace")
    showGlobalToast("简历已删除", "success")
  } catch {
    showGlobalToast("删除失败，请重试", "error")
  }
}

// —— 简历右键菜单 ——
const resumeMenu = ref({ open: false, x: 0, y: 0, resumeId: 0, anchor: null as HTMLElement | null })
const RESUME_MENU_WIDTH = 172
const RESUME_MENU_HEIGHT = 150

function openResumeMenu(event: MouseEvent, resumeId: number) {
  event.preventDefault()
  const anchor = (event.currentTarget as HTMLElement) || null
  let clientX = event.clientX
  let clientY = event.clientY
  if (clientX === 0 && clientY === 0 && anchor) {
    const rect = anchor.getBoundingClientRect()
    clientX = rect.left
    clientY = rect.bottom + 4
  }
  resumeMenu.value = {
    open: true,
    x: Math.max(8, Math.min(clientX, window.innerWidth - RESUME_MENU_WIDTH - 8)),
    y: Math.max(8, Math.min(clientY, window.innerHeight - RESUME_MENU_HEIGHT - 8)),
    resumeId,
    anchor,
  }
}

function closeResumeMenu() {
  resumeMenu.value.open = false
}

/** Esc 关掉右键菜单（确认气泡自己处理 Esc） */
function handleEscape(event: KeyboardEvent) {
  if (event.key === "Escape" && resumeMenu.value.open) resumeMenu.value.open = false
}

async function menuOpenResume() {
  const id = resumeMenu.value.resumeId
  closeResumeMenu()
  if (!id) return
  if (activeId.value === id) {
    await expandActive(id)
    return
  }
  await openResume(id)
}

async function menuNewSession() {
  const id = resumeMenu.value.resumeId
  closeResumeMenu()
  if (id) await newSession(id)
}

async function menuDuplicateResume() {
  const id = resumeMenu.value.resumeId
  closeResumeMenu()
  if (!id) return
  // 同一份简历的重复点击走同一个幂等键：后端回放第一次的结果而不是再建一份。
  const requestId = duplicateRequestIds.get(id) || newRequestId()
  duplicateRequestIds.set(id, requestId)
  try {
    await store.duplicateResume(id, requestId)
    duplicateRequestIds.delete(id)
    showGlobalToast("已复制一份", "success")
  } catch {
    showGlobalToast("复制失败，请重试", "error")
  }
}

function menuDeleteResume() {
  const { resumeId, anchor } = resumeMenu.value
  closeResumeMenu()
  if (resumeId) askRemoveResume(resumeId, anchor)
}

function startRename(resumeId: number, sessionId: number, title: string) {
  editingSessionId.value = sessionId
  editingTitle.value = title || ""
  void nextTick(() => renameInput.value?.[0]?.focus())
}

async function commitRename(resumeId: number, sessionId: number) {
  const next = editingTitle.value.trim()
  const current = chatStore.sessions(resumeId).find((item) => item.id === sessionId)
  editingSessionId.value = null
  if (!next || !current || next === current.title) return
  try {
    await chatStore.renameSession(resumeId, sessionId, next)
  } catch {
    showGlobalToast("重命名失败，请重试", "error")
  }
}

</script>

<template>
  <!-- 侧栏不是浮层：桌面下是 static 分栏，移动端抽屉全宽时也压在内容上，
       两种情况都不该有投影（已有 border-r 分界）。阴影只给真正的浮层（§6.25）。 -->
  <aside
    v-bind="$attrs"
    class="fixed inset-y-0 left-0 z-drawer flex h-full w-[272px] shrink-0 select-none flex-col border-r border-zinc-200/60 bg-zinc-50 transition-transform duration-150 ease-out md:static md:z-auto md:w-[248px] md:translate-x-0 md:bg-zinc-50/60 "
    :class="drawerOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'"
  >
    <div class="shrink-0 px-3 pt-3">
      <div class="flex items-center">
        <RouterLink to="/workspace" class="flex flex-1 items-center rounded-lg px-2 py-1.5 transition-colors hover:bg-zinc-200/50" @click.prevent="goWorkspaceHome">
          <BrandLogo size="sm" />
        </RouterLink>
        <button
          type="button"
          class="grid h-8 w-8 shrink-0 place-items-center rounded-md text-zinc-500 transition-colors hover:bg-zinc-200/50 hover:text-zinc-900 md:hidden"
          aria-label="收起侧栏"
          @click="closeDrawer"
        >
          <X class="h-4 w-4" />
        </button>
      </div>
    </div>

    <!-- 并列行统一 4px 间隙（space-y-1）：相邻行的 hover/选中底色不能贴成一条 -->
    <div class="shrink-0 space-y-1 px-2 pt-2">
      <button
        type="button"
        class="flex h-9 w-full items-center gap-2 rounded-md px-3 text-[13.5px] font-medium text-zinc-800 transition-colors hover:bg-zinc-200/50"
        @click="startCreate('choice')"
      >
        <Plus class="h-4 w-4 shrink-0 text-zinc-600" />
        <span>新建简历</span>
      </button>
      <button
        type="button"
        class="flex h-9 w-full items-center gap-2 rounded-md px-3 text-[13.5px] font-medium text-zinc-700 transition-colors hover:bg-zinc-200/50 hover:text-zinc-900"
        @click="startCreate('ai')"
      >
        <Sparkles class="h-4 w-4 shrink-0 text-zinc-600" />
        <span>AI 生成简历</span>
      </button>
      <RouterLink
        v-for="nav in navItems"
        :key="nav.to"
        :to="nav.to"
        class="flex h-9 w-full items-center gap-2 rounded-md px-3 text-[13.5px] transition-colors"
        :class="
          route.path === nav.to
            ? 'bg-zinc-200/60 font-semibold text-zinc-900'
            : 'font-medium text-zinc-600 hover:bg-zinc-200/40 hover:text-zinc-900'
        "
      >
        <component :is="nav.icon" class="h-4 w-4 shrink-0" :class="route.path === nav.to ? 'text-zinc-700' : 'text-zinc-600'" />
        <span>{{ nav.label }}</span>
      </RouterLink>
    </div>

    <div class="mt-3 shrink-0 px-2">
      <div class="relative">
        <Search class="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
        <input
          v-model="searchQuery"
          type="text"
          placeholder="搜索简历或对话"
          class="h-8 w-full rounded-lg border-0 bg-white/60 pl-[34px] pr-8 text-[12.5px] text-zinc-800 outline-none ring-1 ring-zinc-200/60 transition-colors placeholder:text-zinc-400 focus:bg-white focus:ring-zinc-300"
          @keydown.esc="searchQuery = ''"
        />
        <button
          v-if="searchQuery"
          type="button"
          class="absolute right-1 top-1/2 grid h-6 w-6 -translate-y-1/2 place-items-center rounded text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-700"
          aria-label="清空搜索"
          @click="searchQuery = ''"
        >
          <X class="h-3 w-3" />
        </button>
      </div>
    </div>

    <!-- 分组标题独占一行、不带图标：文字落在 20 轨，与下面条目的图标对齐；
         图标属于条目而不是分组（WorkBuddy 的空间标题同样是无图标的一行）。 -->
    <div v-if="!isSearching" class="mt-4 flex h-6 shrink-0 items-center gap-2 px-5 text-xs font-medium text-zinc-500">
      <span>简历</span>
      <span v-if="store.resumeListTotal" class="tabular-nums text-zinc-400">{{ store.resumeListTotal }}</span>
      <RouterLink
        v-if="store.resumeListTotal"
        to="/workspace/resumes"
        class="ml-auto text-xs font-normal text-zinc-400 transition-colors hover:text-zinc-900"
        @click="closeDrawer"
      >
        全部
      </RouterLink>
    </div>

    <div v-if="!isSearching" class="thin-scrollbar mt-1.5 min-h-0 flex-1 overflow-y-auto px-2 pb-2">
      <div v-if="loading && !store.resumeList.length" class="space-y-1 px-1 pt-1">
        <div v-for="i in 4" :key="i" class="h-8 animate-pulse rounded-md bg-zinc-200/60"></div>
      </div>

      <p v-else-if="!store.resumeList.length" class="px-2 py-6 text-center text-[12.5px] leading-5 text-zinc-400">
        还没有简历<br />点击上方「新建简历」开始
      </p>

      <div v-for="item in store.resumeList" :key="item.id" class="mb-1">
        <div
          class="group flex w-full items-center gap-1 rounded-md pr-1.5 transition-colors"
          :class="resumeRowClass(item.id)"
          @contextmenu.prevent.stop="openResumeMenu($event, item.id)"
        >
          <button
            type="button"
            class="flex min-w-0 flex-1 items-center gap-1.5 rounded-md py-1.5 pl-3 pr-0 text-left"
            :aria-label="item.title || '无标题简历'"
            @click="openResume(item.id)"
          >
            <FileText class="h-3.5 w-3.5 shrink-0 text-zinc-600" />
            <span class="min-w-0 flex-1">
              <!-- 父行标题不挂原生 title：hover 弹出的深色气泡会盖住紧邻的会话行（截图里直接压住了下一行）。
                   全文只走 aria-label 这个语义出口，视觉上不再有气泡；要读全文点开简历，编辑器顶栏是完整标题。 -->
              <span class="block truncate text-[13.5px] font-medium leading-5">{{ item.title || "无标题简历" }}</span>
            </span>
          </button>
          <!-- 时间戳与右侧动作在 flex 中互斥显隐（静止显示当前简历时间并与子行右缘对齐；
               hover / focus-within / 触屏切换到操作按钮），标题自然截断，绝不重叠文字。 -->
          <span
            v-if="activeId === item.id"
            class="touch-hide-meta shrink-0 text-[11.5px] tabular-nums text-zinc-400 group-hover:hidden group-focus-within:hidden [@media(hover:none)]:hidden"
          >
            {{ formatRelativeTime(item.update_time) }}
          </span>
          <span class="touch-always-visible hidden shrink-0 items-center gap-1 group-hover:flex group-focus-within:flex [@media(hover:none)]:flex">
            <button
              type="button"
              data-new-session
              data-tooltip-placement="top"
              class="hit-area grid h-5 w-5 place-items-center rounded text-zinc-400 transition-colors hover:text-zinc-800"
              title="新建对话"
              aria-label="新建对话"
              @click.stop="newSession(item.id)"
            >
              <MessageSquarePlus class="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              data-tooltip-placement="top"
              class="hit-area grid h-5 w-5 place-items-center rounded text-zinc-400 transition-colors hover:text-zinc-800"
              title="更多操作"
              aria-label="简历更多操作"
              @click.stop="openResumeMenu($event, item.id)"
            >
              <MoreHorizontal class="h-3.5 w-3.5" />
            </button>
          </span>
          <!-- 收起/展开箭头不挂 tooltip：箭头语义自明（WorkBuddy 同样不给），悬停时
               还要被「+」的加号挡在同一格里；带 title 只会在指针停住后被浏览器弹原生白框。 -->
          <button
            type="button"
            class="hit-area flex h-5 w-5 shrink-0 items-center justify-center rounded text-zinc-400 transition-colors hover:text-zinc-800"
            :aria-label="isExpanded(item.id) ? '收起对话' : '展开对话'"
            :aria-expanded="isExpanded(item.id)"
            @click.stop="toggleExpanded(item.id)"
          >
            <ChevronRight class="h-3.5 w-3.5 transition-transform" :class="isExpanded(item.id) ? 'rotate-90' : ''" />
          </button>
        </div>

        <!-- 会话列表不缩进容器，只缩进文字：选中底色和父行同宽；行间留空隙，选中块不跟邻居粘成一片 -->
        <div v-if="isExpanded(item.id)" class="mt-1.5 pb-1">
          <div v-if="chatStore.loadingResumeId === item.id && !chatStore.sessions(item.id).length" class="py-1 pl-8">
            <div class="h-6 w-32 animate-pulse rounded bg-zinc-200/60"></div>
          </div>

          <div
            v-for="session in sessionPreviews[item.id]?.list || []"
            :key="session.id"
            data-session-row
            class="group/session relative mb-1 flex w-full cursor-pointer items-center gap-1.5 rounded-md py-1.5 pl-8 pr-2 text-left transition-colors"
            :class="isActiveSession(item.id, session.id) ? 'bg-zinc-200/60 text-zinc-900' : 'text-zinc-600 hover:bg-zinc-200/40 hover:text-zinc-900'"
            @click="openSession(item.id, session.id)"
            @dblclick.stop="startRename(item.id, session.id, session.title)"
          >
            <Pin v-if="session.is_pinned" class="absolute left-3 top-1/2 h-3 w-3 -translate-y-1/2 text-amber-500" />
            <span class="min-w-0 flex-1">
              <input
                v-if="editingSessionId === session.id"
                ref="renameInput"
                v-model="editingTitle"
                type="text"
                class="w-full rounded border border-zinc-300 bg-white px-1 py-0.5 text-[12px] outline-none focus:border-zinc-400"
                @click.stop
                @keydown.enter="if (!$event.isComposing) { $event.preventDefault(); commitRename(item.id, session.id) }"
                @keydown.esc.prevent="editingSessionId = null"
                @blur="commitRename(item.id, session.id)"
              />
              <button
                v-else
                type="button"
                class="block w-full min-w-0 text-left"
                :aria-label="session.title || '无标题对话'"
              >
                <span
                  class="block truncate text-[13px] leading-5"
                  :class="isActiveSession(item.id, session.id) ? 'font-semibold' : ''"
                >{{ session.title || "无标题对话" }}</span>
              </button>
            </span>
            <template v-if="editingSessionId !== session.id">
              <span class="touch-hide-meta shrink-0 text-[11.5px] tabular-nums text-zinc-400 group-hover/session:hidden group-focus-within/session:hidden [@media(hover:none)]:hidden">{{ formatRelativeTime(session.update_time) }}</span>
              <!-- 右侧 16px 槽 + 6px gap 抵消父行常驻展开箭头占的 22px：父子两行的时间戳右缘落在同一列。
                   hover / focus-within 时收起这个槽，让位给重命名 / 置顶 / 删除按钮，触屏端直接常显操作组。 -->
              <span class="touch-hide-meta w-4 shrink-0 group-hover/session:hidden group-focus-within/session:hidden [@media(hover:none)]:hidden" aria-hidden="true"></span>
              <span class="touch-always-visible hidden shrink-0 items-center gap-1 group-hover/session:flex group-focus-within/session:flex [@media(hover:none)]:flex">
                <button
                  type="button"
                  class="hit-area flex h-5 w-5 shrink-0 items-center justify-center rounded text-zinc-400 transition-colors hover:bg-zinc-200/70 hover:text-zinc-800"
                  aria-label="重命名对话"
                  @click.stop="startRename(item.id, session.id, session.title)"
                >
                  <Pencil class="h-3 w-3" />
                </button>
                <button
                  type="button"
                  class="hit-area flex h-5 w-5 shrink-0 items-center justify-center rounded text-zinc-400 transition-colors hover:bg-amber-50 hover:text-amber-600"
                  :class="session.is_pinned ? 'text-amber-500' : ''"
                  :aria-label="session.is_pinned ? '取消置顶' : '置顶对话'"
                  :disabled="pinningId === session.id"
                  @click.stop="togglePin(item.id, session)"
                >
                  <Pin class="h-3 w-3" :class="session.is_pinned ? 'fill-amber-400' : ''" />
                </button>
                <button
                  type="button"
                  class="hit-area flex h-5 w-5 shrink-0 items-center justify-center rounded text-zinc-400 transition-colors hover:bg-red-50 hover:text-red-500"
                  aria-label="删除对话"
                  @click.stop="askRemoveSession($event, item.id, session)"
                >
                  <Trash2 class="h-3 w-3" />
                </button>
              </span>
            </template>
          </div>

          <!-- 对话过多时只露前 5 条，其余折到「查看更多 (N)」；文字与父行、会话行同落 40 轨 -->
          <button
            v-if="sessionPreviews[item.id]?.canToggle"
            type="button"
            data-session-more
            class="mb-1 flex w-full items-center gap-1.5 rounded-md py-1 pl-8 pr-2 text-left text-[12px] text-zinc-500 transition-colors hover:bg-zinc-200/40 hover:text-zinc-900"
            :aria-expanded="Boolean(sessionPreviews[item.id]?.expanded)"
            @click="toggleSessionOverflow(item.id)"
          >
            <span>{{ sessionPreviews[item.id]?.expanded ? "收起" : "查看更多 (" + sessionPreviews[item.id]?.hidden + ")" }}</span>
            <ChevronDown class="h-3 w-3 shrink-0 transition-transform" :class="sessionPreviews[item.id]?.expanded ? 'rotate-180' : ''" />
          </button>
        </div>
      </div>

      <!-- 侧栏只拉最近 50 份，超出的去「全部简历」面板看 -->
      <RouterLink
        v-if="store.resumeListTotal > store.resumeList.length"
        to="/workspace/resumes"
        class="mt-1 flex h-7 items-center gap-1.5 rounded-md px-3 text-[12px] text-zinc-500 transition-colors hover:bg-zinc-200/40 hover:text-zinc-900"
      >
        <Files class="h-3 w-3 shrink-0" />
        <span>查看全部 {{ store.resumeListTotal }} 份</span>
        <ChevronRight class="ml-auto h-3 w-3 shrink-0" />
      </RouterLink>
    </div>

    <!-- 搜索结果：简历按标题本地过滤，对话走后端跨简历搜索 -->
    <div v-else class="thin-scrollbar mt-4 min-h-0 flex-1 overflow-y-auto px-2 pb-2">
      <p
        v-if="!searchLoading && !matchedResumes.length && !searchResults.length"
        class="px-3 py-6 text-center text-[12px] leading-5 text-zinc-400"
      >
        没有匹配的简历或对话
      </p>

      <div v-if="matchedResumes.length" class="mb-3">
        <div class="flex items-center gap-2 px-3 pb-1 text-xs font-medium text-zinc-500">
          <span>简历</span>
          <span class="tabular-nums text-zinc-400">{{ matchedResumes.length }}</span>
        </div>
        <button
          v-for="item in matchedResumes"
          :key="item.id"
          type="button"
          class="mb-1 flex w-full items-center gap-1.5 rounded-lg px-3 py-1.5 text-left text-zinc-700 transition-colors hover:bg-zinc-200/50"
          @click="openResume(item.id)"
        >
          <Files class="h-3.5 w-3.5 shrink-0 text-zinc-600" />
          <span class="min-w-0 flex-1 truncate text-[13px] font-medium">{{ item.title || "无标题简历" }}</span>
          <span v-if="activeId === item.id" class="shrink-0 text-xs text-zinc-400">当前</span>
        </button>
      </div>

      <div>
        <div class="flex items-center gap-2 px-3 pb-1 text-xs font-medium text-zinc-500">
          <span>对话</span>
          <span v-if="searchResults.length" class="tabular-nums text-zinc-400">{{ searchResults.length }}</span>
        </div>

        <div v-if="searchLoading" class="space-y-1 px-1">
          <div v-for="i in 3" :key="i" class="h-9 animate-pulse rounded-lg bg-zinc-200/60"></div>
        </div>

        <template v-else>
          <button
            v-for="item in searchResults"
            :key="`${item.resume_id}-${item.id}`"
            type="button"
            class="mb-1 flex w-full items-start gap-1.5 rounded-lg px-3 py-1.5 text-left transition-colors hover:bg-zinc-200/50"
            @click="openSearchSession(item)"
          >
            <Pin v-if="item.is_pinned" class="mt-0.5 h-3 w-3 shrink-0 text-amber-500" />
            <MessageSquare v-else class="mt-0.5 h-3.5 w-3.5 shrink-0 text-zinc-600" />
            <span class="min-w-0 flex-1">
              <span class="block truncate text-[13px] font-medium leading-4 text-zinc-800">{{ item.title || "无标题对话" }}</span>
              <span class="block truncate text-xs leading-4 text-zinc-400">{{ item.resume_title || "未知简历" }}</span>
            </span>
          </button>
          <p v-if="!searchResults.length" class="px-3 py-3 text-center text-[12px] text-zinc-400">没有匹配的对话</p>
        </template>
      </div>
    </div>

    <WorkspaceUserMenu />
  </aside>

  <!-- 简历右键菜单 -->
  <Teleport to="body">
    <div
      v-if="resumeMenu.open"
      class="fixed inset-0 z-scrim"
      @mousedown.self="closeResumeMenu"
      @contextmenu.prevent="closeResumeMenu"
      @wheel.prevent="closeResumeMenu"
    >
      <div
        class="fixed space-y-1 rounded-xl border border-zinc-200 bg-white p-1 shadow-wb-popup"
        :style="{ width: `${RESUME_MENU_WIDTH}px`, left: `${resumeMenu.x}px`, top: `${resumeMenu.y}px` }"
      >
        <button
          type="button"
          class="flex h-8 w-full items-center gap-2 rounded-md px-2 text-[12.5px] text-zinc-700 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
          @click="menuOpenResume"
        >
          <FolderOpen class="h-3.5 w-3.5 shrink-0 text-zinc-400" />
          <span>打开</span>
        </button>
        <button
          type="button"
          class="flex h-8 w-full items-center gap-2 rounded-md px-2 text-[12.5px] text-zinc-700 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
          @click="menuNewSession"
        >
          <Plus class="h-3.5 w-3.5 shrink-0 text-zinc-400" />
          <span>新建对话</span>
        </button>
        <button
          type="button"
          class="flex h-8 w-full items-center gap-2 rounded-md px-2 text-[12.5px] text-zinc-700 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
          @click="menuDuplicateResume"
        >
          <Copy class="h-3.5 w-3.5 shrink-0 text-zinc-400" />
          <span>复制简历</span>
        </button>
        <div class="my-1 h-px bg-zinc-100"></div>
        <button
          type="button"
          class="flex h-8 w-full items-center gap-2 rounded-md px-2 text-[12.5px] text-red-600 transition-colors hover:bg-red-50"
          @click="menuDeleteResume"
        >
          <Trash2 class="h-3.5 w-3.5 shrink-0" />
          <span>删除简历</span>
        </button>
      </div>
    </div>
  </Teleport>

  <!-- 删除确认：贴着被删的对话或简历那一行弹出 -->
  <ConfirmPopover
    v-model:open="deleteOpen"
    :anchor="pendingDelete?.anchor || null"
    :title="pendingDelete?.title || ''"
    :description="pendingDelete?.description"
    confirm-text="确认删除"
    @confirm="confirmDelete"
    @cancel="pendingDelete = null"
  />
</template>
