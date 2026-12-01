<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, onUnmounted, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"
import { CheckCircle2, ChevronDown, Download, FileJson, FileText, History, LoaderCircle, MoreHorizontal, PanelLeft, Redo2, Save, Settings, Share2, Sparkles, Trash2, Undo2, X, Edit3, Eye, Pencil, AlertCircle, LayoutTemplate, Menu } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import ActionMenu from "@/components/ui/dropdown/ActionMenu.vue"
import FlowAgentIcon from "@/components/common/FlowAgentIcon.vue"
import FlowPointIcon from "@/components/ui/FlowPointIcon.vue"
import ModuleSidebar from "@/components/editor/ModuleSidebar.vue"
import ResumeFormPanel, { type SaveToLibraryPayload } from "@/components/editor/ResumeFormPanel.vue"
import InfoLibraryPickerDialog from "@/components/editor/InfoLibraryPickerDialog.vue"
import ResumeReviewPanel from "@/components/editor/review/ResumeReviewPanel.vue"
import StyleSettingsDrawer from "@/components/editor/StyleSettingsDrawer.vue"
import TemplatePickerDrawer from "@/components/editor/TemplatePickerDrawer.vue"
import A4Preview from "@/components/preview/A4Preview.vue"
import ResumeAiChatPanel from "@/components/ai/ResumeAiChatPanel.vue"
import { TEMPLATE_DEFAULTS, normalizeResumeData, useResumeStore } from "@/stores/resume"
import type { ResumeItem } from "@/types/resume"
import { RESUME_TITLE_MAX } from "@/types/resume"
import { useChatStore } from "@/stores/chat"
import { useEditorStore } from "@/stores/editor"
import { exportJsonApi, exportPdfApi } from "@/api/export"
import { getFlowPointSummaryApi, type AiChatAttachment, type FlowPointSummary, type PendingQuestion, type QuestionAnswer } from "@/api/ai"
import { duplicateResumeApi, updateResumeApi } from "@/api/resume"
import { applyInfoFragmentsApi, createInfoFragmentApi } from "@/api/infoFragment"
import { listTemplatesApi, type TemplateItem } from "@/api/template"
import ConfirmDialog from "@/components/ui/dialog/ConfirmDialog.vue"
import ResumeShareDialog from "@/components/resume/ResumeShareDialog.vue"
import ResumeVersionDialog from "@/components/resume/ResumeVersionDialog.vue"
import QuestionDialog from "@/components/ai/QuestionDialog.vue"
import SaveAsResumeDialog from "@/components/ai/SaveAsResumeDialog.vue"
import { showGlobalToast } from "@/utils/toast"
import { createPresetSection } from "@/utils/resumePresets"
import { errorMessage } from "@/utils/errorText"
import { newRequestId } from "@/utils/requestId"
import { takeChatHandoff } from "@/utils/chatHandoff"
import { applyResumeLanguage, normalizeResumeLanguage } from "@/utils/resumeLocale"
import { useWorkspaceBridge } from "@/composables/useWorkspaceBridge"
import { useWorkspaceDrawer } from "@/composables/useWorkspaceDrawer"
import { useResumeChatStream } from "@/composables/useResumeChatStream"
import { useChatModels } from "@/composables/useChatModels"
import { useResumeHistory } from "@/composables/useResumeHistory"
import { useResumePreview } from "@/composables/useResumePreview"
import { buildSelectedResumeData, diffResume } from "@/utils/aiDiff"
import { API_BASE_URL, isConflictError } from "@/api/request"
import { resolveInfoLibraryKind } from "@/lib/infoLibraryMap"

const props = withDefaults(defineProps<{ resumeId?: number }>(), { resumeId: 0 })
const route = useRoute()
const router = useRouter()
const { registerFlushSave, clearFlushSave } = useWorkspaceBridge()
const { openDrawer, drawerOpen } = useWorkspaceDrawer()
const resumeStore = useResumeStore()
const chatStore = useChatStore()
const editor = useEditorStore()
const showStyle = ref(false)
const mobileMenuOpen = ref(false)
const mobileMenuRef = ref<HTMLElement | null>(null)
const mobileMenuTriggerRef = ref<HTMLElement | null>(null)
const showTemplateModal = ref(false)
const templates = ref<TemplateItem[]>([])
const templatesLoading = ref(false)
const templatesError = ref("")
const showDeleteConfirm = ref(false)
const showShareDialog = ref(false)
const showVersionDialog = ref(false)
const infoLibraryPickerOpen = ref(false)
const infoLibraryPickerSection = ref<{ sectionKey: string; sectionTitle: string; presetType?: string }>({
  sectionKey: "work",
  sectionTitle: "工作经历",
})
const infoLibraryApplying = ref(false)

function openInfoLibraryImport(payload: { sectionKey: string; sectionTitle: string; presetType?: string }) {
  infoLibraryPickerSection.value = payload
  infoLibraryPickerOpen.value = true
}

async function handleApplyInfoFragments(fragmentIds: number[]) {
  if (!resumeStore.currentResume || !fragmentIds.length || infoLibraryApplying.value) return
  if (guardSaveConflict()) return
  infoLibraryApplying.value = true
  try {
    cancelDebouncedSave()
    flushHistoryCommit()
    if (!editor.saved) await save({ refreshPreview: false })
    const result = await applyInfoFragmentsApi(resumeId.value, fragmentIds)
    await resumeStore.fetchResumeDetail(resumeId.value)
    saveConflict.value = null
    commitEditorHistory("从信息库导入")
    editor.setSaved(true)
    await refreshPreviewLatest()
    infoLibraryPickerOpen.value = false
    showGlobalToast(
      result.added?.length ? `已导入 ${result.added.length} 条信息到当前简历` : "所选信息已在简历中",
      "success",
    )
  } catch (error: unknown) {
    showGlobalToast(errorMessage(error, "导入信息失败，请稍后重试"), "error")
  } finally {
    infoLibraryApplying.value = false
  }
}

async function handleSaveToLibrary(payload: SaveToLibraryPayload) {
  const kind = resolveInfoLibraryKind(payload.sectionKey, payload.presetType)
  if (!kind) return
  const cleanPayload: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(payload.item || {})) {
    if (key === "id" || (kind === "basic" && (key === "avatar" || key === "field_config" || key === "custom_fields"))) continue
    cleanPayload[key] = value
  }
  const hasContent = Object.values(cleanPayload).some((v) =>
    Array.isArray(v) ? v.some((x) => String(x || "").trim()) : String(v || "").trim(),
  )
  if (!hasContent) {
    showGlobalToast("当前条目还没有可保存的内容", "error")
    return
  }
  try {
    await createInfoFragmentApi({ kind, payload: cleanPayload })
    showGlobalToast("已存入信息库，可在其它简历中一键复用", "success")
  } catch (error: unknown) {
    showGlobalToast(errorMessage(error, "存入信息库失败，请稍后重试"), "error")
  }
}

async function goToInfoLibraryFromPicker() {
  infoLibraryPickerOpen.value = false
  if (!editor.saved && !saveConflict.value) await save({ refreshPreview: false }).catch(() => undefined)
  router.push("/workspace/info")
}

function triggerDelete() {
  mobileMenuOpen.value = false
  showDeleteConfirm.value = true
}

async function confirmDelete() {
  if (!resumeStore.currentResume?.id) return
  const deletedId = resumeStore.currentResume.id
  try {
    await resumeStore.deleteResume(deletedId)
    chatStore.forgetResume(deletedId)
    showDeleteConfirm.value = false
    showGlobalToast("删除成功", "success")
    router.push("/workspace")
  } catch (error) {
    showGlobalToast("删除失败，请重试", "error")
  }
}

function toggleMobileMenu() {
  mobileMenuOpen.value = !mobileMenuOpen.value
}

async function fetchTemplatesList() {
  templatesLoading.value = true
  templatesError.value = ""
  try {
    templates.value = await listTemplatesApi()
  } catch (err: unknown) {
    templatesError.value = errorMessage(err, "模板列表加载失败，请重试")
  } finally {
    templatesLoading.value = false
  }
}

async function openTemplateModal() {
  if (showTemplateModal.value) {
    showTemplateModal.value = false
    return
  }
  showTemplateModal.value = true
  showStyle.value = false
  if (!templates.value.length && !templatesLoading.value) {
    await fetchTemplatesList()
  }
}
async function selectTemplate(templateId: string) {
  if (guardSaveConflict()) return
  if (resumeStore.currentResume?.template_id === templateId && editor.saved) {
    showTemplateModal.value = false
    return
  }
  if (resumeStore.templateConfig && resumeStore.currentResume) {
    const prevTemplateId = resumeStore.currentResume.template_id
    const prevTemplateConfig = JSON.parse(JSON.stringify(resumeStore.templateConfig))
    resumeStore.templateConfig.template_id = templateId
    resumeStore.currentResume.template_id = templateId
    const defaults = TEMPLATE_DEFAULTS[templateId]
    if (defaults) {
      resumeStore.templateConfig.theme_color = defaults.theme_color
      resumeStore.templateConfig.bg_color = defaults.bg_color
      resumeStore.templateConfig.icon_color = defaults.icon_color
      resumeStore.templateConfig.header_icon_color = defaults.icon_color
      if (defaults.line_height) resumeStore.templateConfig.line_height = defaults.line_height
    }
    cancelDebouncedSave()
    flushHistoryCommit()
    editor.saved = false
    try {
      await save()
      commitEditorHistory("切换模板")
      showTemplateModal.value = false
      showGlobalToast("已应用新模板并保存", "success")
    } catch (err: unknown) {
      if (resumeStore.currentResume) {
        resumeStore.currentResume.template_id = prevTemplateId
        resumeStore.currentResume.template_config = prevTemplateConfig
      }
      showGlobalToast(errorMessage(err, "应用模板失败，请重试"), "error")
    }
    return
  }
  showTemplateModal.value = false
}
type SidePanel = "none" | "style" | "chat" | "outline" | "suggestions" | "global"
const sidePanel = ref<SidePanel>("chat")


const mainMode = ref<"edit" | "ai">("ai")
const mobileTab = ref<"edit" | "ai" | "preview">("edit")

// 当前会话：会话列表与选中态都在 chat store 里（侧栏共用），这里只跟随它。
const activeSessionId = computed(() => chatStore.activeSessionId(resumeId.value))
const flowPointSummary = ref<FlowPointSummary | null>(null)
// 补充信息对话框（ask_user_questions → pending_questions）
const questionsDialogOpen = ref(false)
const questionsDialogList = ref<PendingQuestion[]>([])
// JD匹配链路：应用前可选择「应用到当前简历」或「另存为新简历（不改原简历）」
const saveAsDialogOpen = ref(false)
const saveAsTitle = ref("")
const saveAsLoading = ref(false)
// 「另存为新简历」的幂等键：失败重试复用同一个，不会多出一份副本。
const saveAsRequestId = ref("")
const saveAsDraftData = ref<Record<string, any> | null>(null)
const jdOptimizedMessageId = ref<number | null>(null)
// 模型选择与能力加载跟首页共用一份（composables/useChatModels.ts），绑定名保持原样。
const {
  loaded: aiCapabilityLoaded,
  selectedKey: selectedChatModelKey,
  chatModels,
  modelChoices,
  effectiveModelId: effectiveChatModelId,
  effectiveUserModelId,
  supportsImages: supportsChatImages,
  load: loadAiCapability,
  refreshUserModels: loadUserModels,
} = useChatModels()

const isMobile = ref(false)

/**
 * 左栏（内容编辑 / Flow Agent）默认占工作区一半略多，预览让出空间。
 * 拖拽后的宽度记在 localStorage 里，下次进来沿用；没拖过则跟随窗口宽度保持比例。
 */
const PANEL_STORAGE_KEY = 'vitaflow_editor_panel_width'
const PANEL_MIN = 400
const PANEL_DEFAULT_MIN = 520
const PANEL_MAX = 1000
const PANEL_RATIO = 0.52
const PREVIEW_MIN_WIDTH = 380
const SPLITTER_WIDTH = 16

function maxPanelWidth() {
  const containerWidth = workspaceRef.value?.clientWidth || Math.max(window.innerWidth - 248, 640)
  return Math.max(PANEL_MIN, Math.min(PANEL_MAX, containerWidth - PREVIEW_MIN_WIDTH - SPLITTER_WIDTH))
}

function clampPanelWidth(width: number) {
  return Math.round(Math.min(Math.max(width, PANEL_MIN), maxPanelWidth()))
}

function preferredPanelWidth() {
  const containerWidth = workspaceRef.value?.clientWidth || Math.max(window.innerWidth - 248, 640)
  const available = Math.max(containerWidth - SPLITTER_WIDTH, 640)
  return clampPanelWidth(Math.max(available * PANEL_RATIO, PANEL_DEFAULT_MIN))
}

function savedPanelWidth() {
  try {
    const raw = Number(localStorage.getItem(PANEL_STORAGE_KEY) || 0)
    return Number.isFinite(raw) && raw >= PANEL_MIN ? clampPanelWidth(raw) : 0
  } catch {
    return 0
  }
}

const leftPanelWidth = ref(560)
const isWide = computed(() => !isMobile.value && leftPanelWidth.value >= 800)
let resizeHandler: () => void

const workspaceRef = ref<HTMLElement | null>(null)

/**
 * 「紧凑模式」按工作区实际可用宽度判断，不看视口：外层应用侧栏常驻
 * 248px，视口 800 时主区只剩 552px，三栏（编辑 >=400 + 预览 >=380 +
 * 分隔条 16）根本摆不下，硬挤会把预览压成一条。低于 900px 就切成
 * 单栏 + 底部分段切换，与 §4「按容器而非视口判断」一致。
 * isMobile 这个名字沿用历史，语义已是「紧凑模式」。
 */
const COMPACT_WIDTH = 900

function applyCompact(compact: boolean) {
  if (compact === isMobile.value) return
  isMobile.value = compact
  // 紧凑模式下底部分段把 mobileTab 与 mainMode 绑成一套状态，
  // 进入时同步一次，避免出现「高亮编辑、内容却是 Agent」。
  if (compact && mobileTab.value !== 'preview') {
    mainMode.value = mobileTab.value === 'ai' ? 'ai' : 'edit'
  }
}

// 根 div 带 v-if（等简历数据加载），onMounted 时 ref 可能还是 null。
// 必须等它落地再挂 ResizeObserver，否则紧凑模式永远不会触发。
watch(
  workspaceRef,
  (el, _prev, onCleanup) => {
    if (!el) return
    const ro = new ResizeObserver(([entry]) => {
      applyCompact(entry.contentRect.width < COMPACT_WIDTH)
      if (!isMobile.value) {
        const saved = savedPanelWidth()
        leftPanelWidth.value = saved ? clampPanelWidth(saved) : preferredPanelWidth()
      }
    })
    ro.observe(el)
    applyCompact(el.clientWidth < COMPACT_WIDTH)
    if (!isMobile.value) {
      const saved = savedPanelWidth()
      leftPanelWidth.value = saved ? clampPanelWidth(saved) : preferredPanelWidth()
    }
    onCleanup(() => ro.disconnect())
  },
  { immediate: true, flush: "post" },
)

function handleMobileMenuOutside(event: PointerEvent) {
  if (!mobileMenuOpen.value) return
  const target = event.target as Node | null
  if (!target) return
  if (mobileMenuRef.value?.contains(target) || mobileMenuTriggerRef.value?.contains(target)) return
  mobileMenuOpen.value = false
}

function handleMobileMenuEscape(event: KeyboardEvent) {
  if (event.key === "Escape" && mobileMenuOpen.value) {
    event.preventDefault()
    mobileMenuOpen.value = false
  }
}

watch(isMobile, (mobile) => {
  if (!mobile) mobileMenuOpen.value = false
})

onMounted(() => {
  leftPanelWidth.value = savedPanelWidth() || preferredPanelWidth()
  resizeHandler = () => {
    const saved = savedPanelWidth()
    leftPanelWidth.value = saved ? clampPanelWidth(saved) : preferredPanelWidth()
  }
  window.addEventListener('resize', resizeHandler)
  window.addEventListener('keydown', handleHistoryShortcut)
  window.addEventListener('keydown', handleMobileMenuEscape)
  document.addEventListener('pointerdown', handleMobileMenuOutside)
  document.addEventListener('visibilitychange', refreshPreviewIfDirty)
  // 切到后台先存一次：移动端切走后随时可能被回收，比 pagehide 更早也更可靠。
  document.addEventListener('visibilitychange', handleHideSave)
  window.addEventListener('pagehide', handlePageHide)
  window.addEventListener('beforeunload', handleBeforeUnload)
  
  getFlowPointSummaryApi().then((data) => (flowPointSummary.value = data)).catch(() => null)
})

onUnmounted(() => {
  if (resizeHandler) window.removeEventListener('resize', resizeHandler)
  window.removeEventListener('keydown', handleHistoryShortcut)
  window.removeEventListener('keydown', handleMobileMenuEscape)
  document.removeEventListener('pointerdown', handleMobileMenuOutside)
  document.removeEventListener('visibilitychange', refreshPreviewIfDirty)
  document.removeEventListener('visibilitychange', handleHideSave)
  window.removeEventListener('pagehide', handlePageHide)
  window.removeEventListener('beforeunload', handleBeforeUnload)
  disposePreview()
})

watch(sidePanel, (newVal) => {
  if (newVal === "chat") {
    if (!chatLoaded.value) loadChatMessages()
    if (!aiCapabilityLoaded.value) loadAiCapability()
    else loadUserModels()
  }
})

const isResizing = ref(false)
let activeResizeCleanup: (() => void) | null = null

function startResize(e: MouseEvent) {
  e.preventDefault()   // 防止按下瞬间就起一个文字选区
  activeResizeCleanup?.()
  isResizing.value = true
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
  
  const startX = e.clientX
  const startWidth = leftPanelWidth.value
  
  function onMouseMove(e: MouseEvent) {
    if (!isResizing.value) return
    // 在窗口外松开鼠标时收不到 mouseup，userSelect: none 会永久留在 body 上。
    // buttons 为 0 说明键已经松开，就地收尾。
    if (e.buttons === 0) {
      onMouseUp()
      return
    }
    const delta = e.clientX - startX
    leftPanelWidth.value = clampPanelWidth(startWidth + delta)
  }
  
  function cleanup(persist: boolean) {
    isResizing.value = false
    document.body.style.cursor = ''
    document.body.style.userSelect = ''
    document.removeEventListener('mousemove', onMouseMove)
    document.removeEventListener('mouseup', onMouseUp)
    window.removeEventListener('blur', onMouseUp)
    activeResizeCleanup = null
    if (persist) {
      try {
        localStorage.setItem(PANEL_STORAGE_KEY, String(leftPanelWidth.value))
      } catch {
        // 隐私模式或配额满时忽略持久化失败
      }
    }
  }

  function onMouseUp() {
    cleanup(true)
  }

  activeResizeCleanup = () => cleanup(false)
  
  document.addEventListener('mousemove', onMouseMove)
  document.addEventListener('mouseup', onMouseUp)
  window.addEventListener('blur', onMouseUp)
}

const exportLoading = ref<"" | "pdf" | "json">("")
const applySuccess = ref(false)
let applyTimer: ReturnType<typeof setTimeout> | undefined
let focusOutTimer: ReturnType<typeof setTimeout> | undefined
let saveDebounceTimer: ReturnType<typeof setTimeout> | undefined
let saveChain: Promise<unknown> = Promise.resolve()
const resumeId = computed(() => props.resumeId || Number(route.params.id))

/** 撤销/重做：快照采集、防抖提交、快捷键。 */
const {
  captureEditorSnapshot,
  commitEditorHistory,
  cancelHistoryCommit,
  scheduleHistoryCommit,
  flushHistoryCommit,
  restoreHistorySnapshot,
  undoLastChange,
  redoLastChange,
  handleHistoryShortcut,
  markChanged,
} = useResumeHistory({ save: () => save().catch(() => undefined), cancelDebouncedSave, debouncedSave })

/**
 * 对话回合（发送/重新生成/确认修改/清空）全部收在 composable 里：
 * 原来 send 与 regenerate 各复制了一份流式处理，约 100 行重复。
 * 这里只负责把「页面侧的业务动作」注入进去，绑定名保持原样以便模板不动。
 */
const chatPanelRef = ref<InstanceType<typeof ResumeAiChatPanel> | null>(null)

const {
  messages: chatMessages,
  loading: chatLoading,
  loaded: chatLoaded,
  error: chatError,
  insufficientPointsMessage,
  decisionLoadingId: chatDecisionLoadingId,
  sessionSwitchLock,
  load: loadChatMessages,
  send: sendChatMessage,
  regenerate: regenerateChatMessage,
  stopTurn: stopChatTurn,
  decide: resolveChatDecision,
  clear: clearChatMessages,
  startNewSession: startNewChatSession,
  reset: resetChatSession,
} = useResumeChatStream({
  resumeId,
  supportsImages: supportsChatImages,
  modelConfigId: effectiveChatModelId,
  userModelId: effectiveUserModelId,
  ensureReady: async () => {
    if (!resumeStore.currentResume) return false
    if (guardSaveConflict()) return false
    if (!aiCapabilityLoaded.value) await loadAiCapability()
    return true
  },
  flushHistory: flushHistoryCommit,
  beforeRequest: async () => {
    if (saveConflict.value) {
      showGlobalToast(CONFLICT_GUARD_MESSAGE, "error")
      throw new Error(CONFLICT_GUARD_MESSAGE)
    }
    if (!editor.saved) await save({ refreshPreview: false })
  },
  applyResumeSnapshot: async () => {
    if (!resumeStore.currentResume) return
    cancelDebouncedSave()
    // 服务端刚写过，本地 revision 必须跟着新详情走；顺带清掉之前的冲突横幅。
    await resumeStore.fetchResumeDetail(resumeId.value)
    saveConflict.value = null
    commitEditorHistory("AI 助手修改")
    editor.setSaved(true)
    showApplySuccess()
  },
  /**
   * 主按钮「应用」的合并基准 = 当前简历。
   *
   * 全选后结果与「提案的整包快照」在没人动过的字段上完全等价（`aiDiff.spec`
   * 里有这条断言），差别只在于提案之后用户手动改过的内容会保留下来。
   * 想逐条取舍走审阅台，那边会显式传 merged，不走这里。
   */
  buildMergedResumeData: (optimized) => {
    const current = resumeStore.resumeData
    if (!current || !optimized) return undefined
    const sections = diffResume(current, optimized)
    const allIds = sections.flatMap((section) => section.changes.map((change) => change.id))
    return buildSelectedResumeData(current, optimized, allIds, sections)
  },
  currentRevision: () => resumeStore.currentResume?.revision,
  onRevisionConflict: async () => {
    if (!resumeStore.currentResume) return
    cancelDebouncedSave()
    await resumeStore.fetchResumeDetail(resumeId.value)
    saveConflict.value = null
    editor.setSaved(true)
  },
  onPendingQuestions: (list) => {
    questionsDialogList.value = list
    questionsDialogOpen.value = true
  },
  onJdOptimized: (messageId) => {
    jdOptimizedMessageId.value = messageId
  },
  onPointsUsed: (points, kind) => {
    showGlobalToast(`本次${kind === "chat" ? "对话" : "重新生成"}消耗了 ${points} 点 Flow Points`, "success")
  },
  onTurnEnd: () => {
    getFlowPointSummaryApi().then((data) => (flowPointSummary.value = data)).catch(() => null)
  },
  onRestoreDraft: (content, attachments) => {
    chatPanelRef.value?.restoreDraft(content, attachments)
  },
  onDecisionApplied: (message, action, response) => {
    if (action !== "apply") return
    if (!response?.resume_data) {
      // 只入库、不改简历：简历无需刷新，提示用户去信息库查看即可
      showGlobalToast("已保存到信息库")
      return
    }
    if (!resumeStore.resumeData?.layout.section_order.includes(editor.currentSection)) editor.setCurrentSection("basics")
    if (jdOptimizedMessageId.value !== null && Number(message.id) === jdOptimizedMessageId.value) {
      jdOptimizedMessageId.value = null
    }
  },
})

/** 右侧预览与 AI 修改审阅态：缩放、单飞刷新、勾选驱动的合并预览。 */
const {
  previewPaneRef,
  previewScale,
  previewAutoFit,
  zoomPreview,
  previewMode,
  setPreviewMode,
  pdfPreviewLoading,
  pdfPreviewError,
  refreshPreviewPdf,
  previewRefreshing,
  refreshPreviewLatest,
  refreshPreviewIfDirty,
  selectedDiffIds,
  reviewOverrides,
  reviewActive,
  reviewGroups,
  pendingReviewMessage,
  pendingReviewChangeCount,
  toggleReviewChange,
  toggleReviewSection,
  toggleAllReviewChanges,
  updateReviewOverride,
  resetReviewOverride,
  buildSelectedSnapshot,
  applySelectedReviewChanges,
  dismissReview,
  goToReviewMode,
  dispose: disposePreview,
} = useResumePreview({
  resumeId,
  isMobile,
  mobileTab,
  chatMessages,
  applyDecision: resolveChatDecision,
  onReviewModeRequested: () => {
    mainMode.value = "edit"
    if (isMobile.value) mobileTab.value = "edit"
  },
  beforePdfPreview: async () => {
    cancelDebouncedSave()
    if (saveConflict.value) throw new Error(CONFLICT_GUARD_MESSAGE)
    if (!editor.saved) await save({ refreshPreview: false })
  },
})

const pendingIsJdMatch = computed(() => {
  const target = pendingReviewMessage.value
  if (!target?.optimized_resume_data) return false
  if (jdOptimizedMessageId.value !== null && Number(target.id) === jdOptimizedMessageId.value) return true
  const idx = chatMessages.value.findIndex((item) => item.id === target.id)
  for (let i = idx - 1; i >= 0; i--) {
    const prev = chatMessages.value[i]
    if (prev.role === "user") {
      const text = (prev.content || "").trim()
      return text.startsWith("/JD匹配") || text.startsWith("/JD优化")
    }
  }
  return false
})

function openSaveAsWithSnapshot(snapshot: Record<string, any> | null) {
  if (!snapshot) return
  saveAsDraftData.value = snapshot
  saveAsRequestId.value = ""
  saveAsTitle.value = `${resumeStore.currentResume?.title || "简历"} · JD匹配`
  saveAsDialogOpen.value = true
}

function openSaveAsFromReview() {
  openSaveAsWithSnapshot(buildSelectedSnapshot())
}

function openSaveAsFromChat(message: { optimized_resume_data?: any }) {
  const current = resumeStore.resumeData
  const optimized = message?.optimized_resume_data
  if (!current || !optimized) return
  const sections = diffResume(current, optimized)
  const allIds = sections.flatMap((section) => section.changes.map((change) => change.id))
  const merged = buildSelectedResumeData(current, optimized, allIds, sections)
  openSaveAsWithSnapshot(merged)
}

/** 审阅台的「放弃」= 拒掉这次提案（沿用对话卡片的决策链路）。 */
function discardReview() {
  if (pendingReviewMessage.value) void resolveChatDecision(pendingReviewMessage.value, "reject")
}

function debouncedSave() {
  if (saveDebounceTimer) clearTimeout(saveDebounceTimer)
  saveDebounceTimer = setTimeout(() => {
    saveDebounceTimer = undefined
    void save().catch(() => undefined)
  }, 1500)
}

function cancelDebouncedSave() {
  if (!saveDebounceTimer) return
  clearTimeout(saveDebounceTimer)
  saveDebounceTimer = undefined
}

onMounted(async () => {
  await loadResumeEditor()
  await sendInitialPrompt()
})

async function handleSendChatMessage(content: string, attachments: AiChatAttachment[] = []) {
  if (guardSaveConflict()) {
    chatPanelRef.value?.restoreDraft(content, attachments)
    return
  }
  await sendChatMessage(content, attachments)
}

async function loadResumeEditor() {
  try {
    await resumeStore.fetchResumeDetail(resumeId.value)
    // 重新加载就是「以服务端为准」，重置保存态并清除上一份简历遗留的冲突横幅。
    editor.setSaved(true)
    saveConflict.value = null
    if (!resumeStore.currentResume?.resume_data.layout.section_order.includes(editor.currentSection)) {
      editor.setCurrentSection("basics")
    }
    const initialSnapshot = captureEditorSnapshot()
    if (initialSnapshot) editor.resetHistory(initialSnapshot)
    if (sidePanel.value === "chat") {
      if (!chatLoaded.value) loadChatMessages()
      if (!aiCapabilityLoaded.value) loadAiCapability()
    }
  } catch (error: unknown) {
    console.error("Failed to load resume:", error)
    showGlobalToast("简历不存在或无权限访问", "error")
    router.replace("/workspace")
  }
}

// 同组件路由跳转（如「另存为新简历」后跳到副本）不会重新挂载，需手动重载
watch(resumeId, async (newId, oldId) => {
  if (!newId || newId === oldId) return
  // 切简历前把上一份落库：`performSave` 用提交时捕获的 id，不会写错人。
  // 原来是直接 cancel，防抖窗口里的改动会静默消失。
  await flushPendingSave().catch(() => undefined)
  cancelHistoryCommit()
  editor.setCurrentSection("basics")
  resetChatSession()
  await loadResumeEditor()
})

onBeforeUnmount(() => {
  activeResizeCleanup?.()
  if (applyTimer) clearTimeout(applyTimer)
  if (focusOutTimer) clearTimeout(focusOutTimer)
  // 路由守卫已经 flush 过时这里是空操作；非路由卸载（父级 v-if 切换、切简历换
  // key）拦不到守卫，必须在销毁前把改动送出去。Vue 不等 onBeforeUnmount 的
  // promise，所以只能发出去、不能保证完成后才销毁——请求本身不受影响。
  if (!editor.saved) void flushPendingSave().catch(() => undefined)
  clearFlushSave(flushPendingSave)
  cancelDebouncedSave()
  cancelHistoryCommit()
  editor.setCurrentSection("basics")
})

// 侧栏切换会话：只换消息数组，不重挂整个编辑器。流式回合进行中不允许切走，
// 否则增量事件会写进另一条会话的气泡里。必须先拦 chatLoading 再看内部建会话锁。
let revertingSession = false
watch(activeSessionId, async (next, prev) => {
  if (revertingSession) return
  if (!next || next === prev) return
  if (chatLoading.value) {
    revertingSession = true
    try {
      chatStore.setActiveSession(resumeId.value, prev ?? null)
      showGlobalToast("正在回复中，请先停止或等待回复完成后再切换对话", "error")
    } finally {
      await nextTick()
      revertingSession = false
    }
    return
  }
  if (sessionSwitchLock.value) return
  await loadChatMessages()
})



/**
 * 保存指纹。
 *
 * 用来回答一个问题：「响应回来的时候，本地内容还是我发出去的那份吗？」
 * PUT 在途期间用户继续打字是常态，服务端只存了发出那一刻的快照；不比对就
 * `setSaved(true)`，界面会一边显示「已保存」一边丢掉这段输入。
 */
function contentFingerprint(resume: ResumeItem) {
  return JSON.stringify([
    resume.title,
    resume.language,
    resume.template_id,
    resume.resume_data,
    resume.template_config,
  ])
}

/**
 * 写入冲突：服务端回 409 说明「我读到的那一版已经有人改过」（另一个标签页、
 * AI 采纳、版本恢复都可能）。
 *
 * 处理原则是**不静默覆盖**：暂停自动保存，把「载入最新版 / 保留我的版本」
 * 交给用户选。自动重试会在两边都持续编辑时打成 409 风暴。
 */
const CONFLICT_GUARD_MESSAGE = "请先处理顶部的保存冲突后再操作"
const saveConflict = ref<{ latestRevision: number | null; message: string } | null>(null)

function guardSaveConflict(): boolean {
  if (!saveConflict.value) return false
  showGlobalToast(CONFLICT_GUARD_MESSAGE, "error")
  return true
}

/**
 * 保存请求体。
 *
 * 与 `handlePageHide` 共用一份，避免「正常保存」和「关页兜底」提交的字段
 * 不一致——那种偏差最难查，因为只有刷新那一下才会命中。
 *
 * `expectRevision: false` 用于用户明确选择「覆盖」或关页兜底：前者是用户的
 * 决定，后者已经没有任何界面可以提示冲突了。
 */
function buildSavePayload(resume: ResumeItem, options: { expectRevision?: boolean } = {}) {
  const config = resume.template_config
  const payload: Record<string, unknown> = {
    title: resume.title,
    language: resume.language,
    resume_data: resume.resume_data,
    template_id: config.template_id,
    template_config: config,
  }
  if (options.expectRevision !== false && typeof resume.revision === "number") {
    payload.expect_revision = resume.revision
  }
  return payload
}

async function performSave(options: { refreshPreview?: boolean; force?: boolean } = {}) {
  if (!resumeStore.currentResume) return
  const { refreshPreview = true, force = false } = options
  // 冲突未解决时不自动重试：抛错而非静默成功，避免调用方误以为已落库。
  if (saveConflict.value && !force) throw new Error(CONFLICT_GUARD_MESSAGE)
  const target = resumeStore.currentResume
  const targetId = target.id
  // 模板选择器只改 template_config，落库前把 template_id 对齐，避免两个字段各说各话。
  target.template_id = target.template_config.template_id
  const payload = buildSavePayload(target, { expectRevision: !force })
  const sentFingerprint = contentFingerprint(target)
  editor.setSaving(true)
  try {
    await resumeStore.updateResume(payload, targetId)
    // 有在途编辑（或已经切走简历）时不刷新预览、也不置「已保存」：预览拿的是
    // 服务端的旧快照，刷了反而倒退；saved 保持 false，既有的防抖会再存一次。
    if (resumeStore.currentResume?.id !== targetId || contentFingerprint(resumeStore.currentResume) !== sentFingerprint) return
    if (refreshPreview) await refreshPreviewLatest()
    editor.setSaved(true)
  } catch (error) {
    if (isConflictError(error)) {
      const latest = Number((error.data as { latest_revision?: unknown } | null)?.latest_revision)
      saveConflict.value = {
        latestRevision: Number.isFinite(latest) ? latest : null,
        message: error.message,
      }
      // 数据没坏，只是需要用户决定用哪一版，别把状态条打成「保存失败」。
      editor.saveError = false
      throw error
    }
    editor.saveError = true
    throw error
  } finally {
    editor.setSaving(false)
  }
}

function save(options: { refreshPreview?: boolean; force?: boolean } = {}) {
  saveChain = saveChain.catch(() => undefined).then(() => performSave(options))
  return saveChain
}

/** 冲突出口 A：放弃本地改动，以服务端最新版为准。 */
async function loadLatestResumeFromServer() {
  if (!resumeStore.currentResume) return
  cancelDebouncedSave()
  cancelHistoryCommit()
  try {
    await resumeStore.fetchResumeDetail(resumeId.value)
    commitEditorHistory("载入最新版本")
    editor.setSaved(true)
    saveConflict.value = null
    if (!resumeStore.resumeData?.layout.section_order.includes(editor.currentSection)) {
      editor.setCurrentSection("basics")
    }
    await refreshPreviewLatest()
    showGlobalToast("已载入最新版本", "success")
  } catch {
    showGlobalToast("载入最新版本失败，请刷新页面重试", "error")
  }
}

/** 冲突出口 B：用户明确要求用本地版本覆盖远端（会写出一条新版本）。 */
function keepLocalResume() {
  if (!resumeStore.currentResume) return
  saveConflict.value = null
  editor.saveError = false
  editor.setSaved(false)
  void save({ force: true })
    .then(() => showGlobalToast("已用本地版本覆盖", "success"))
    .catch(() => showGlobalToast("保存失败，请稍后重试", "error"))
}

async function saveAndGoToAiRecords() {
  mobileMenuOpen.value = false
  if (guardSaveConflict()) return
  try {
    if (!editor.saved) await save({ refreshPreview: false })
    router.push("/workspace/ai-records")
  } catch {
    showGlobalToast("保存简历失败，请稍后重试", "error")
  }
}

async function openShareDialog() {
  mobileMenuOpen.value = false
  if (guardSaveConflict()) return
  try {
    if (!editor.saved) await save({ refreshPreview: false })
    showShareDialog.value = true
  } catch {
    showGlobalToast("保存简历失败，请稍后重试", "error")
  }
}

/** 版本面板里的对比基于「已保存的内容」，仅在有未保存改动时先落库，避免多余 PUT。 */
async function openVersionDialog() {
  mobileMenuOpen.value = false
  if (guardSaveConflict()) return
  try {
    if (!editor.saved) await save({ refreshPreview: false })
    showVersionDialog.value = true
  } catch {
    showGlobalToast("保存简历失败，请稍后重试", "error")
  }
}

/** 恢复成功后整份数据以服务端返回为准：本地草稿、撤销栈和预览都要跟着重置。 */
async function onVersionRestored(resume: ResumeItem) {
  cancelDebouncedSave()
  cancelHistoryCommit()
  // 恢复本身就是一次服务端写入：冲突横幅到此为止，本地以返回的新版本为准。
  saveConflict.value = null
  resumeStore.applyRestoredResume(resume)
  commitEditorHistory("恢复到历史版本")
  editor.setSaved(true)
  if (!resumeStore.resumeData?.layout.section_order.includes(editor.currentSection)) {
    editor.setCurrentSection("basics")
  }
  await refreshPreviewLatest()
}

/**
 * 预览可见性：桌面端右栏常驻；移动端只在「预览」tab 里；页面切到后台一律算不可见。
 * 不可见时不发请求，只记一笔欠账，等回来再补。
 */
function setResumeLanguage(language: "zh-CN" | "en") {
  const current = resumeStore.currentResume
  if (!current) return
  const previousLanguage = normalizeResumeLanguage(current.language)
  if (previousLanguage === language) return
  applyResumeLanguage(current.resume_data, previousLanguage, language)
  current.resume_data.layout.language_locked = true
  current.language = language
  current.resume_data = normalizeResumeData(current.resume_data, language)
  markChanged("切换简历语言")
}

async function resetStyleChanged() {
  if (guardSaveConflict()) return
  markChanged("恢复默认样式")
  cancelDebouncedSave()
  flushHistoryCommit()
  try {
    await save()
  } catch (error: unknown) {
    showGlobalToast(errorMessage(error, "保存默认样式失败"), "error")
  }
}

async function fitOnePageLayout() {
  if (guardSaveConflict()) return
  const cfg = resumeStore.templateConfig as Record<string, any> | undefined
  if (!cfg) return
  const applyPreset = (preset: Record<string, number>) => {
    let changed = false
    for (const [key, target] of Object.entries(preset)) {
      const current = Number(cfg[key] ?? target)
      if (Number.isFinite(current) && current > target) {
        cfg[key] = target
        changed = true
      }
    }
    return changed
  }
  const compactPreset: Record<string, number> = {
    line_height: 1.38,
    body_font_size: 12,
    name_font_size: 24,
    title_font_size: 15,
    page_margin_top: 10,
    page_margin_bottom: 10,
    page_margin_left: 13,
    page_margin_right: 13,
    next_page_margin_top: 10,
    next_page_margin_bottom: 10,
    section_margin_top: 6,
    section_margin_bottom: 6,
    section_title_margin_bottom: 4,
  }
  const tightPreset: Record<string, number> = {
    line_height: 1.25,
    body_font_size: 11,
    name_font_size: 22,
    title_font_size: 14,
    page_margin_top: 8,
    page_margin_bottom: 8,
    page_margin_left: 10,
    page_margin_right: 10,
    next_page_margin_top: 8,
    next_page_margin_bottom: 8,
    section_margin_top: 4,
    section_margin_bottom: 4,
    section_title_margin_bottom: 3,
  }
  let tier: "compact" | "tight" | "none" = "none"
  if (applyPreset(compactPreset)) tier = "compact"
  else if (applyPreset(tightPreset)) tier = "tight"

  if (tier === "none") {
    showGlobalToast("已收紧至推荐极限，建议精简部分正文或使用 Flow Agent 润色压缩", "success", 4000)
    return
  }
  markChanged("一键适配一页")
  cancelDebouncedSave()
  flushHistoryCommit()
  try {
    await save()
    showGlobalToast(
      tier === "compact"
        ? "已收紧行高与页边距（可 Ctrl+Z 撤销）；如仍超页可再次点击进一步收紧"
        : "已切换至紧凑一页排版（可 Ctrl+Z 撤销）",
      "success",
      4000,
    )
  } catch (error: unknown) {
    showGlobalToast(errorMessage(error, "保存排版设置失败"), "error")
  }
}

function addCustomSection(presetType?: string) {
  const data = resumeStore.resumeData
  if (!data) return
  const section = createPresetSection(presetType)
  data.custom_sections.push(section)
  data.layout.section_order.push(section.id)
  data.layout.section_titles[section.id] = section.title
  editor.setCurrentSection(section.id)
  markChanged(presetType ? `添加${section.title}` : "添加自定义模块")
}

function removeCustomSection(key: string) {
  const data = resumeStore.resumeData
  if (!data) return
  data.custom_sections = data.custom_sections.filter((item) => item.id !== key)
  data.layout.section_order = data.layout.section_order.filter((item) => item !== key)
  delete data.layout.section_titles[key]
  if (data.layout.field_labels) delete data.layout.field_labels[key]
  editor.setCurrentSection("basics")
  markChanged()
}

function selectSection(key: string) {
  editor.setCurrentSection(key)
}

const exportMenuItems = [
  { key: "pdf", label: "导出 PDF", icon: FileText },
  { key: "json", label: "导出 JSON", icon: FileJson },
]

/** 两种格式都要先落库：导出的是「已保存」的简历，不是编辑器内存里的草稿。 */
async function runExport(kind: "pdf" | "json") {
  if (exportLoading.value) return
  if (guardSaveConflict()) return
  exportLoading.value = kind
  try {
    if (!editor.saved) await save({ refreshPreview: false })
    const title = resumeStore.currentResume?.title || "简历"
    if (kind === "pdf") await exportPdfApi(resumeId.value, title)
    else await exportJsonApi(resumeId.value, title)
  } catch (error: unknown) {
    showGlobalToast(errorMessage(error, kind === "pdf" ? "PDF 导出失败" : "JSON 导出失败"), "error")
  } finally {
    exportLoading.value = ""
  }
}

function handleExportSelect(key: string) {
  void runExport(key === "json" ? "json" : "pdf")
}

function showApplySuccess() {
  applySuccess.value = true
  if (applyTimer) clearTimeout(applyTimer)
  applyTimer = setTimeout(() => (applySuccess.value = false), 1800)
}

/** 补充信息框提交：把答案合成一条对话消息，模型据此继续生成提案。 */
async function submitQuestionAnswers(answers: QuestionAnswer[]) {
  questionsDialogOpen.value = false
  const lines = answers.map((item, index) => `${index + 1}. ${item.question}\n答：${item.answer || "（跳过）"}`)
  await sendChatMessage(`【补充信息】\n${lines.join("\n")}`)
}

/** 气泡里的「填写补充信息」按钮：仅最新一条待回答消息可打开。 */
function handleAnswerQuestions(message: any) {
  if (chatLoading.value || !message?.pending_questions?.length) return
  questionsDialogList.value = message.pending_questions
  questionsDialogOpen.value = true
}

const moreActionItems = [
  { key: "delete", label: "删除当前简历", icon: Trash2, danger: true },
]

function handleMoreActionSelect(key: string) {
  if (key === "delete") triggerDelete()
}

async function confirmSaveAsNewResume(title: string) {
  if (saveAsLoading.value) return
  saveAsLoading.value = true
  // 幂等键按「这次另存」生成：失败重试不会在列表里多出一份副本。
  saveAsRequestId.value = saveAsRequestId.value || newRequestId()
  try {
    const created = (await duplicateResumeApi(resumeId.value, {
      title,
      request_id: saveAsRequestId.value,
    })) as ResumeItem
    const current = resumeStore.currentResume
    if (saveAsDraftData.value && current) {
      await updateResumeApi(created.id, {
        title,
        language: current.language,
        template_id: current.template_config.template_id,
        template_config: current.template_config,
        resume_data: saveAsDraftData.value as any,
      })
    }
    saveAsRequestId.value = ""
    saveAsDraftData.value = null
    saveAsDialogOpen.value = false
    jdOptimizedMessageId.value = null
    dismissReview()
    await resumeStore.fetchResumeList().catch(() => null)
    showGlobalToast("已另存为新简历，原简历保持不变", "success")
    router.push(`/workspace/${created.id}`)
  } catch (error: unknown) {
    showGlobalToast(errorMessage(error, "另存失败，请重试"), "error")
  } finally {
    saveAsLoading.value = false
  }
}

function openStylePanel() {
  if (showStyle.value) {
    showStyle.value = false
    return
  }
  showStyle.value = true
  showTemplateModal.value = false
}

function handleFocusOut(event: Event) {
  const target = event.target as HTMLElement | null
  if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable)) {
    if (focusOutTimer) clearTimeout(focusOutTimer)
    focusOutTimer = setTimeout(() => {
      focusOutTimer = undefined
      if (!saveConflict.value && !editor.saved && !editor.saving) {
        cancelDebouncedSave()
        void save().catch(() => undefined)
      }
    }, 450)
  }
}

// —— 工作区桥接：侧栏切换简历前先落库，避免防抖间隙里丢改动 ——
const initialPromptSent = ref(false)

async function flushPendingSave() {
  cancelDebouncedSave()
  flushHistoryCommit()
  // 冲突未解决：自动保存已暂停，这里也不重试（重试只会再撞一次）。关页时由
  // beforeunload 拦一下，让用户知道有未保存的改动。
  if (saveConflict.value) return
  if (!editor.saved) await save({ refreshPreview: false })
}

/** 页面被隐藏 / 关闭时的落库尝试：丢弃防抖但保留「不等结果」的语义。 */
function handleHideSave() {
  if (document.visibilityState !== "hidden" || editor.saved) return
  void flushPendingSave().catch(() => undefined)
}

/**
 * 刷新 / 关标签页的最后一道兜底：路由守卫拦不住 F5。
 *
 * 用 `keepalive` 让请求在文档销毁后继续发出。它没有响应回调，也无法走 axios
 * 的 401 重登，所以只做「原样提交一次」；体积超过 60KB 就放弃——keepalive
 * 配额约 64KB，硬发会整条失败，而截断请求体会把简历存坏。
 */
function handlePageHide() {
  if (editor.saved || saveConflict.value) return
  const resume = resumeStore.currentResume
  const token = localStorage.getItem("vitaflow_token")
  if (!resume || !token) return
  // 关页没有响应可看，带版本号只会白撞一次 409（而且失败后什么都不剩），
  // 这里按「放弃冲突保护」提交——能救回内容比协议严格更重要。
  const body = JSON.stringify(buildSavePayload(resume, { expectRevision: false }))
  if (new Blob([body]).size > 60000) return
  void fetch(`${API_BASE_URL}/resumes/${resume.id}`, {
    method: "PUT",
    keepalive: true,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body,
  }).catch(() => undefined)
}

/**
 * 有未保存改动、保存失败或写入冲突时拦一下关页/刷新，避免用户直接关掉丢稿。
 */
function handleBeforeUnload(event: BeforeUnloadEvent) {
  if (!saveConflict.value && !editor.saveError && editor.saved) return
  event.preventDefault()
  event.returnValue = ""
}

onMounted(() => {
  registerFlushSave(flushPendingSave)
})

/** 从工作区首页带着一句话进来时，把它作为第一条对话直接发出去。 */
async function sendInitialPrompt() {
  const raw = route.query.prompt
  const queryText = Array.isArray(raw) ? raw[0] : raw
  if (!resumeStore.currentResume) return
  // 交接只读一次：读完即删，刷新页面不会重复发送。
  const handoff = takeChatHandoff()
  const text = (handoff?.prompt || queryText || "").trim()
  const attachments = handoff?.attachments || []
  if ((!text && !attachments.length) || initialPromptSent.value) return
  initialPromptSent.value = true
  if (raw) await router.replace({ path: route.path, query: {} })
  mainMode.value = "ai"
  mobileTab.value = "ai"
  if (sidePanel.value !== "chat") sidePanel.value = "chat"
  if (!chatLoaded.value) await loadChatMessages()
  if (!aiCapabilityLoaded.value) await loadAiCapability()
  // 首页选过模型就沿用；模型已被停用 / 删除时安静回落到默认项。
  if (handoff?.modelKey && modelChoices.value.some((item) => item.value === handoff.modelKey)) {
    selectedChatModelKey.value = handoff.modelKey
  }
  await sendChatMessage(text, attachments)
}
</script>

<template>
  <div v-if="resumeStore.currentResume && resumeStore.currentResume.id === resumeId && resumeStore.resumeData && resumeStore.templateConfig" class="flex h-full min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-white" @focusout="handleFocusOut">
    <!-- Premium Header -->
    <header class="flex h-14 md:h-16 shrink-0 items-center gap-1.5 md:gap-4 border-b border-zinc-200/60 bg-white/80 backdrop-blur-md px-2 md:px-6 relative z-sticky">
      <Button size="icon" variant="ghost" class="md:hidden h-8 w-8 shrink-0 text-zinc-500 hover:text-zinc-900 rounded-lg hover:bg-zinc-100" aria-label="打开侧栏" @click="openDrawer">
        <PanelLeft class="h-4 w-4" />
      </Button>

      <div class="flex items-center gap-1.5 md:gap-3 flex-1 min-w-0">
        <div class="group relative inline-grid items-center min-w-[40px] max-w-[140px] sm:max-w-[400px]">
          <span class="col-start-1 row-start-1 invisible whitespace-pre pl-1 md:pl-2 pr-6 md:pr-8 py-1 border border-transparent text-[14px] sm:text-[18px] font-semibold tracking-tight overflow-hidden">{{ resumeStore.currentResume.title || '无标题简历' }}</span>
          <input 
            v-model="resumeStore.currentResume.title" 
            placeholder="无标题简历"
            size="1"
            :maxlength="RESUME_TITLE_MAX"
            class="peer col-start-1 row-start-1 w-full min-w-0 border border-transparent bg-transparent pl-1 pr-6 md:pl-2 md:pr-8 py-1 text-[14px] sm:text-[18px] font-semibold tracking-tight text-zinc-900 hover:border-zinc-200 hover:bg-wb-hover focus:border-zinc-900 focus:bg-white transition-colors outline-none rounded-md truncate"
            @input="markChanged" 
          />
          <Pencil class="absolute right-1.5 md:right-2.5 h-3.5 w-3.5 text-zinc-400 pointer-events-none opacity-40 transition-opacity group-hover:opacity-100 peer-focus:opacity-0" />
        </div>
        <button
          v-if="editor.saveError"
          type="button"
          class="flex shrink-0 items-center gap-1 md:gap-1.5 rounded-md px-1.5 py-0.5 text-xs font-medium text-red-600 transition-colors hover:bg-red-50 whitespace-nowrap"
          title="点击重试保存"
          @click="save().catch(() => undefined)"
        >
          <AlertCircle class="h-3.5 w-3.5 shrink-0" />
          <span class="hidden sm:inline">保存失败，点击重试</span>
        </button>
        <div
          v-else
          class="flex shrink-0 items-center gap-1 md:gap-1.5 text-xs font-medium transition-colors whitespace-nowrap"
          :class="editor.saving || saveConflict || !editor.saved ? 'text-amber-600' : 'text-zinc-500'"
        >
          <Save v-if="editor.saving" class="h-3 w-3 md:h-3.5 md:w-3.5 animate-pulse shrink-0" />
          <AlertCircle v-else-if="saveConflict" class="h-3 w-3 md:h-3.5 md:w-3.5 shrink-0" />
          <span v-else-if="!editor.saved" class="h-2 w-2 rounded-full bg-amber-500 shrink-0" aria-hidden="true"></span>
          <CheckCircle2 v-else class="h-3 w-3 md:h-3.5 md:w-3.5 shrink-0 text-emerald-500" />
          <span class="hidden sm:inline">
            {{ editor.saving ? "保存中..." : saveConflict ? "保存已暂停（存在冲突）" : !editor.saved ? "有未保存改动" : "已自动保存" }}
          </span>
        </div>
      </div>
      
      <!-- 极简撤销恢复按钮组与操作区 -->
      <div class="ml-auto flex items-center gap-1 md:gap-2.5 shrink-0">
        <div class="flex items-center gap-0.5">
          <Button
            size="icon"
            variant="ghost"
            class="h-8 w-8 rounded-lg text-zinc-400 hover:bg-zinc-100 hover:text-zinc-900 disabled:opacity-30 disabled:hover:bg-transparent"
            :disabled="editor.applyingHistory || !editor.canUndo"
            aria-label="撤销上一步操作"
            @click="undoLastChange"
          >
            <Undo2 class="h-4 w-4" />
          </Button>
          <Button
            size="icon"
            variant="ghost"
            class="h-8 w-8 rounded-lg text-zinc-400 hover:bg-zinc-100 hover:text-zinc-900 disabled:opacity-30 disabled:hover:bg-transparent"
            :disabled="editor.applyingHistory || !editor.canRedo"
            aria-label="恢复上一步操作"
            @click="redoLastChange"
          >
            <Redo2 class="h-4 w-4" />
          </Button>
        </div>

        <div v-if="!isMobile" class="h-6 w-[1px] bg-zinc-200 mx-0.5 md:mx-1"></div>

        <!-- Flow Points 账户余额展示（移动至右侧主功能区，支持点击保存并跳转） -->
        <button
          v-if="flowPointSummary && !isMobile"
          type="button"
          class="flex shrink-0 items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium text-zinc-600 transition-colors hover:bg-zinc-100 hover:text-zinc-900 active:scale-95 tabular-nums"
          :title="`Flow Points 余额 ${flowPointSummary.balance} 点，点击查看明细与兑换`"
          :aria-label="`Flow Points 余额 ${flowPointSummary.balance} 点，前往兑换`"
          @click="saveAndGoToAiRecords"
        >
          <FlowPointIcon class="h-4 w-4 text-zinc-700" />
          <span>{{ Number(flowPointSummary.balance).toLocaleString("zh-CN", { maximumFractionDigits: 1 }) }} 点</span>
        </button>

        <div v-if="flowPointSummary && !isMobile" class="h-6 w-[1px] bg-zinc-200 mx-0.5 md:mx-1"></div>

        <!-- Desktop Action Buttons -->
        <!-- 版本放这一组：原来贴在撤销/重做旁边，三个圆形箭头挨在一起，用户找不到 -->
        <div v-if="!isMobile" class="flex items-center gap-2">
          <Button size="sm" variant="outline" class="flex h-9 shrink-0 items-center justify-center border-zinc-200 px-3 text-[13px] font-medium text-zinc-600 hover:bg-wb-hover hover:text-zinc-900" @click="openTemplateModal">
            <LayoutTemplate class="h-4 w-4 shrink-0" /> <span>模板</span>
          </Button>
          <Button size="sm" variant="outline" class="flex h-9 shrink-0 items-center justify-center border-zinc-200 px-3 text-[13px] font-medium text-zinc-600 hover:bg-wb-hover hover:text-zinc-900" @click="openStylePanel">
            <Settings class="h-4 w-4 shrink-0" /> <span>样式</span>
          </Button>
          <Button size="sm" variant="outline" class="flex h-9 shrink-0 items-center justify-center border-zinc-200 px-3 text-[13px] font-medium text-zinc-600 hover:bg-wb-hover hover:text-zinc-900" title="版本历史" aria-label="版本历史" @click="openVersionDialog">
            <History class="h-4 w-4 shrink-0" /> <span class="hidden xl:inline">版本</span>
          </Button>
          <Button size="sm" variant="outline" class="flex h-9 shrink-0 items-center justify-center border-zinc-200 px-3 text-[13px] font-medium text-zinc-600 hover:bg-wb-hover hover:text-zinc-900" @click="openShareDialog">
            <Share2 class="h-4 w-4 shrink-0" /> <span>分享</span>
          </Button>
          <ActionMenu :items="exportMenuItems" @select="handleExportSelect">
            <template #trigger>
              <Button size="sm" class="flex h-9 shrink-0 items-center justify-center whitespace-nowrap px-4 text-[13px] font-medium" :disabled="!!exportLoading" aria-label="导出简历" aria-haspopup="menu">
                <LoaderCircle v-if="exportLoading" class="h-4 w-4 shrink-0 animate-spin" />
                <Download v-else class="h-4 w-4 shrink-0" />
                <span>导出</span>
                <ChevronDown class="h-3.5 w-3.5 shrink-0 opacity-70" />
              </Button>
            </template>
          </ActionMenu>
          <ActionMenu :items="moreActionItems" @select="handleMoreActionSelect">
            <template #trigger>
              <Button size="icon" variant="ghost" class="h-9 w-9 shrink-0 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900" aria-label="更多操作" aria-haspopup="menu">
                <MoreHorizontal class="h-4 w-4" />
              </Button>
            </template>
          </ActionMenu>
        </div>

        <!-- Mobile Hamburger Button -->
        <button 
          v-if="isMobile"
          ref="mobileMenuTriggerRef"
          type="button"
          @click="toggleMobileMenu" 
          class="p-2 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-zinc-100 focus:outline-none transition-colors"
          :aria-expanded="mobileMenuOpen"
          aria-label="更多操作"
        >
          <Menu v-if="!mobileMenuOpen" class="h-5 w-5" />
          <X v-else class="h-5 w-5" />
        </button>
      </div>

      <!-- Mobile Dropdown Menu -->
      <Transition name="modal-fade">
        <div v-if="isMobile && mobileMenuOpen" ref="mobileMenuRef" class="absolute top-[calc(100%_-_4px)] right-2 z-popover w-40 space-y-0.5 rounded-xl border border-zinc-200 bg-white p-1.5 shadow-wb-popup">
          <div v-if="flowPointSummary" class="flex items-center justify-between px-2.5 py-2 rounded-lg bg-zinc-100/70 text-zinc-700 text-xs font-medium mb-1 cursor-pointer hover:bg-zinc-200/50 transition-colors" @click="saveAndGoToAiRecords">
            <div class="flex items-center gap-1.5">
              <FlowPointIcon class="h-3.5 w-3.5 text-zinc-600" />
              <span>余额</span>
            </div>
            <span class="font-semibold text-zinc-900">{{ flowPointSummary.balance }}</span>
          </div>
          <button 
            type="button"
            class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-zinc-700 hover:bg-zinc-100 transition-colors text-xs font-medium"
            @click="mobileMenuOpen = false; openTemplateModal()"
          >
            <LayoutTemplate class="h-3.5 w-3.5 text-zinc-500" />
            <span>模板</span>
          </button>
          <button 
            type="button"
            class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-zinc-700 hover:bg-zinc-100 transition-colors text-xs font-medium"
            @click="mobileMenuOpen = false; openStylePanel()"
          >
            <Settings class="h-4 w-4 text-zinc-500" />
            <span>样式</span>
          </button>
          <button
            type="button"
            class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-zinc-700 hover:bg-zinc-100 transition-colors text-xs font-medium"
            @click="openVersionDialog"
          >
            <History class="h-4 w-4 text-zinc-500" />
            <span>版本历史</span>
          </button>
          <button
            type="button"
            class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-zinc-700 hover:bg-zinc-100 transition-colors text-xs font-medium"
            @click="openShareDialog"
          >
            <Share2 class="h-4 w-4 text-zinc-500" />
            <span>分享</span>
          </button>
          <button 
            type="button"
            class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-red-600 hover:bg-red-50 transition-colors text-xs font-medium"
            @click="triggerDelete"
          >
            <Trash2 class="h-4 w-4 text-red-500" />
            <span>删除当前简历</span>
          </button>
          <button 
            type="button"
            class="flex items-center justify-center w-full gap-2 px-4 py-2.5 rounded-lg bg-wb-primary text-white hover:bg-wb-primary-hover transition active:scale-95 text-xs font-medium mt-2"
            :disabled="!!exportLoading"
            @click="mobileMenuOpen = false; runExport('pdf')"
          >
            <Download class="h-4 w-4 text-zinc-400" />
            <span>导出 PDF</span>
          </button>
          <button
            type="button"
            class="flex items-center justify-center w-full gap-2 px-4 py-2.5 rounded-lg border border-zinc-200 text-zinc-700 hover:bg-wb-hover transition active:scale-95 text-xs font-medium"
            :disabled="!!exportLoading"
            @click="mobileMenuOpen = false; runExport('json')"
          >
            <FileJson class="h-4 w-4 text-zinc-400" />
            <span>导出 JSON</span>
          </button>
        </div>
      </Transition>
    </header>

    <!--
      写入冲突条：自动保存已暂停，等用户决定保留哪一版。
      不做成弹窗——弹窗会挡住编辑器，用户可能正想先看看两边的差异。
    -->
    <div
      v-if="saveConflict"
      role="alert"
      class="flex shrink-0 flex-wrap items-center gap-x-2 gap-y-1.5 border-b border-amber-300/70 bg-amber-50 px-3 py-2 text-[12px] leading-5 text-amber-900 md:px-6 dark:border-amber-400/30 dark:bg-amber-400/10 dark:text-amber-200"
    >
      <AlertCircle class="h-4 w-4 shrink-0" aria-hidden="true" />
      <span class="min-w-0 flex-1">
        这份简历已在别处被更新{{ saveConflict.latestRevision != null ? `（当前第 ${saveConflict.latestRevision} 版）` : '' }}，自动保存已暂停。
      </span>
      <div class="flex shrink-0 items-center gap-1.5">
        <Button size="sm" variant="outline" @click="loadLatestResumeFromServer">载入最新版</Button>
        <Button size="sm" variant="default" @click="keepLocalResume">保留我的版本</Button>
      </div>
    </div>

    <!-- Main Workspace -->
    <div class="relative flex min-h-0 flex-1 overflow-hidden pb-0">
      <div ref="workspaceRef" class="workspace-surface flex min-w-0 flex-1">
        <!-- Left Unified Sidebar -->
        <!-- Left Unified Sidebar -->
        <div :class="['flex-col h-full shrink-0 bg-white overflow-hidden transition-none relative z-raised', (mobileTab === 'edit' || mobileTab === 'ai') ? 'flex w-full' : (isMobile ? 'hidden' : 'flex')]" :style="{ width: isMobile ? '100%' : leftPanelWidth + 'px' }">
          
          <!-- Mode Switcher -->
          <div v-if="!isMobile" class="flex shrink-0 items-center gap-1 border-b border-zinc-200/60 px-2 py-1.5">
            <button
              class="inline-flex h-7 items-center gap-1.5 rounded-lg px-2.5 text-[13px] transition-colors"
              :class="mainMode === 'edit' ? 'bg-zinc-100 font-medium text-zinc-900' : 'text-zinc-500 hover:bg-wb-hover hover:text-zinc-800'"
              @click="mainMode = 'edit'"
            >
              <Edit3 class="h-3.5 w-3.5" />
              <span>内容编辑</span>
            </button>
            <button
              class="inline-flex h-7 items-center gap-1.5 rounded-lg px-2.5 text-[13px] transition-colors"
              :class="mainMode === 'ai' ? 'bg-zinc-100 font-medium text-zinc-900' : 'text-zinc-500 hover:bg-wb-hover hover:text-zinc-800'"
              @click="mainMode = 'ai'; if(sidePanel === 'none') sidePanel = 'chat'"
            >
              <FlowAgentIcon class="h-3.5 w-3.5" :class="mainMode === 'ai' ? 'text-blue-600' : ''" />
              <span>Flow Agent</span>
            </button>
          </div>

          <!-- Traditional Edit Mode -->
          <div v-show="mainMode === 'edit'" class="flex flex-col flex-1 min-h-0 overflow-hidden relative bg-zinc-50/30">
            <!-- 审阅台：一次看完全部模块的改动，不再逐个模块点开找 -->
            <ResumeReviewPanel
              v-if="reviewActive"
              class="relative z-base flex-1 min-h-0 min-w-0"
              :sections="reviewGroups"
              :selected-ids="selectedDiffIds"
              :overrides="reviewOverrides"
              :optimized-data="pendingReviewMessage?.optimized_resume_data"
              :applying="chatDecisionLoadingId === pendingReviewMessage?.id"
              :show-save-as="pendingIsJdMatch"
              @toggle="toggleReviewChange"
              @toggle-section="toggleReviewSection"
              @toggle-all="toggleAllReviewChanges"
              @edit="updateReviewOverride"
              @reset="resetReviewOverride"
              @apply="applySelectedReviewChanges"
              @save-as="openSaveAsFromReview"
              @discard="discardReview"
              @exit="dismissReview"
            />
            <template v-else>
              <!-- 先不看也能回去：顶部留一条回审阅台的入口 -->
              <button
                v-if="pendingReviewMessage"
                class="flex shrink-0 items-center gap-2 border-b border-amber-200 bg-amber-50 px-3 py-2 text-left transition-colors hover:bg-amber-100"
                @click="goToReviewMode"
              >
                <Sparkles class="h-3.5 w-3.5 shrink-0 text-amber-600" />
                <span class="min-w-0 truncate text-[12px] text-amber-700">还有 {{ pendingReviewChangeCount }} 项 AI 修改待确认</span>
                <span class="ml-auto shrink-0 text-[12px] font-medium text-amber-700">查看</span>
              </button>
              <ModuleSidebar
                class="w-full shrink-0 relative z-raised"
                :data="resumeStore.resumeData"
                :current="editor.currentSection"
                @select="selectSection"
                @change="markChanged"
                @add-custom="addCustomSection"
                @remove-custom="removeCustomSection"
              />
              <ResumeFormPanel
                class="relative z-base flex-1 min-h-0 min-w-0"
                :data="resumeStore.resumeData"
                :config="resumeStore.templateConfig"
                :current="editor.currentSection"
                :language="resumeStore.currentResume.language"
                :show-style="false"
                :is-wide="isWide"
                @change="markChanged"
                @open-library-import="openInfoLibraryImport"
                @save-to-library="handleSaveToLibrary"
              />
            </template>
          </div>

          <!-- AI Workbench Mode -->
          <div v-show="mainMode === 'ai'" class="flex flex-col flex-1 min-h-0 overflow-hidden bg-white">
            <div class="relative min-h-0 flex-1 overflow-hidden p-0 md:p-0">
                <ResumeAiChatPanel
                  v-if="sidePanel === 'chat'"
                  ref="chatPanelRef"
                  key="chat"
                  v-model:selected-model-id="selectedChatModelKey"
                  :chat-models="chatModels"
                  :model-choices="modelChoices"
                  :messages="chatMessages"
                  :loading="chatLoading"
                  :error="chatError"
                  :insufficient-points-message="insufficientPointsMessage"
                  :decision-loading-id="chatDecisionLoadingId"
                  :jd-message-id="jdOptimizedMessageId"
                  :active="mainMode === 'ai' && sidePanel === 'chat'"
                  :supports-multimodal="supportsChatImages"
                  @send="handleSendChatMessage"
                  @cancel="stopChatTurn"
                  @regenerate="regenerateChatMessage"
                  @clear="clearChatMessages"
                  @new-session="startNewChatSession"
                  @confirm="resolveChatDecision($event, 'apply')"
                  @save-as="openSaveAsFromChat"
                  @reject="resolveChatDecision($event, 'reject')"
                  @answer-questions="handleAnswerQuestions"
                  @dismiss-points-warning="insufficientPointsMessage = ''"
                  @review="goToReviewMode"
                />
            </div>
          </div>
        </div>

        <!-- 面板分隔线（§6.51）：1px 常驻细线，没有可见把手；16px 命中区靠 ::after 外扩到 24px（WCAG 2.5.8）。
             命中区底色与左栏一致，避免中间露出父级背景色；细线贴右边缘，与预览区相接。 -->
        <div
          v-if="!isMobile"
          data-panel-splitter
          class="group relative z-sticky h-full w-4 shrink-0 cursor-col-resize select-none bg-white after:absolute after:inset-y-0 after:-left-1 after:-right-1 after:content-['']"
          @mousedown="startResize"
        >
          <div data-splitter-line class="splitter-line pointer-events-none absolute inset-y-0 right-0 w-px bg-wb-border transition-colors duration-150 group-hover:bg-wb-primary group-active:bg-wb-primary"></div>
        </div>

        <!-- Preview Canvas -->
        <div ref="previewPaneRef" :class="['relative flex-1 bg-zinc-100/50 flex-col overflow-hidden', mobileTab === 'preview' ? 'flex' : (isMobile ? 'hidden' : 'flex')]">
          <div
            v-if="reviewActive && pendingReviewMessage"
            role="status"
            class="flex shrink-0 flex-wrap items-center gap-2 border-b border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-800"
          >
            <Sparkles class="h-3.5 w-3.5 shrink-0 text-amber-600" />
            <span class="min-w-0 flex-1 font-medium">
              {{ previewMode === "pdf" ? "PDF 精确预览展示的是已保存简历（不含未应用的 AI 建议；切回 HTML 实时可查看建议效果）" : "正在预览 AI 建议（尚未写入简历；此时导出仍为原保存版本）" }}
            </span>
            <button
              type="button"
              class="rounded-md bg-white px-2.5 py-1 font-medium text-zinc-800 ring-1 ring-zinc-200 transition-colors hover:bg-zinc-100"
              @click="goToReviewMode"
            >
              逐条审阅
            </button>
            <button
              type="button"
              class="rounded-md bg-zinc-900 px-2.5 py-1 font-medium text-white transition-colors hover:bg-zinc-800 disabled:opacity-50"
              :disabled="chatDecisionLoadingId === pendingReviewMessage.id || !selectedDiffIds.length"
              @click="applySelectedReviewChanges"
            >
              应用修改
            </button>
          </div>
          <A4Preview
            class="flex-1"
            :html="resumeStore.previewHtml"
            :pdf-blob="resumeStore.previewPdfBlob"
            :scale="previewScale"
            :auto-fit="previewAutoFit"
            :mode="previewMode"
            :show-mode-toggle="true"
            :show-one-page-fit="true"
            :pdf-loading="pdfPreviewLoading"
            :pdf-error="pdfPreviewError"
            @zoom-in="zoomPreview(0.05)"
            @zoom-out="zoomPreview(-0.05)"
            @fit="editor.fitPreviewWidth()"
            @update:mode="setPreviewMode"
            @refresh-pdf="refreshPreviewPdf(true)"
            @fit-one-page="fitOnePageLayout"
          />
          <div v-if="(previewMode === 'html' && previewRefreshing) || (previewMode === 'pdf' && pdfPreviewLoading && resumeStore.previewPdfBlob)" class="pointer-events-none absolute right-5 top-16 rounded-md border border-zinc-200/80 bg-white px-2.5 py-1 text-xs font-medium text-zinc-500">
            {{ previewMode === "pdf" ? "精确 PDF 更新中" : "预览更新中" }}
          </div>
        </div>
      </div>

      <!-- Backdrop for closing side panels when clicking outside -->
      <Transition name="fade">
        <div v-if="showStyle || showTemplateModal" class="absolute inset-0 z-scrim bg-transparent" @click="showStyle = false; showTemplateModal = false"></div>
      </Transition>

      <!-- Style remains a focused utility drawer. -->
      <StyleSettingsDrawer
        :open="showStyle"
        :language="resumeStore.currentResume.language"
        :config="resumeStore.templateConfig"
        @close="showStyle = false"
        @set-language="setResumeLanguage"
        @change="markChanged"
        @reset-default="resetStyleChanged"
        @fit-one-page="fitOnePageLayout"
      />

      <Transition name="apply-success">
        <div v-if="applySuccess" class="pointer-events-none absolute inset-0 z-overlay flex items-center justify-center overflow-hidden">
          <div class="apply-success-ring absolute h-72 w-72 rounded-full border border-blue-400/40"></div>
          <div class="apply-success-ring apply-success-ring--delay absolute h-72 w-72 rounded-full border border-blue-400/30"></div>
          <div class="relative flex items-center gap-3 rounded-lg border border-zinc-200 bg-white px-4 py-3 shadow-wb-popup">
            <span class="flex h-10 w-10 items-center justify-center rounded-full bg-blue-600 text-wb-on-solid"><CheckCircle2 class="h-5 w-5" /></span>
            <div><div class="text-sm font-semibold text-zinc-950">修改已写入简历</div><div class="mt-0.5 text-xs text-zinc-500">预览已同步更新</div></div>
          </div>
        </div>
      </Transition>

      <!-- Template Selection Side Panel (Consistent with Style Panel) -->
      <TemplatePickerDrawer
        :open="showTemplateModal"
        :templates="templates"
        :loading="templatesLoading"
        :error="templatesError"
        :current-template-id="resumeStore.currentResume?.template_id"
        @close="showTemplateModal = false"
        @select="selectTemplate"
        @retry="fetchTemplatesList"
      />
    </div>

    <!-- 紧凑模式底部分段条：作为 flex 底部栏占位，不再 fixed 悬浮压住输入区/表单，且在桌面侧栏展开时仍居中于编辑器主区 -->
    <div
      v-if="isMobile"
      data-compact-bottom-nav
      class="shrink-0 select-none border-t border-zinc-200/70 bg-white px-3 py-1.5"
    >
      <div class="mx-auto flex w-full max-w-[300px] items-center gap-1">
        <button
          type="button"
          class="flex h-8 flex-1 items-center justify-center gap-1.5 rounded-md text-xs transition-colors"
          :class="mobileTab === 'edit' ? 'bg-zinc-100 font-semibold text-zinc-900' : 'text-zinc-500 hover:bg-wb-hover hover:text-zinc-800'"
          @click="mobileTab = 'edit'; mainMode = 'edit'"
        >
          <Edit3 class="h-3.5 w-3.5" />
          <span>编辑</span>
        </button>

        <button
          type="button"
          class="flex h-8 flex-1 items-center justify-center gap-1.5 rounded-md text-xs transition-colors"
          :class="mobileTab === 'ai' ? 'bg-zinc-100 font-semibold text-zinc-900' : 'text-zinc-500 hover:bg-wb-hover hover:text-zinc-800'"
          @click="mobileTab = 'ai'; mainMode = 'ai'; if(sidePanel === 'none') sidePanel = 'chat'"
        >
          <FlowAgentIcon class="h-3.5 w-3.5" :class="mobileTab === 'ai' ? 'text-blue-600' : ''" />
          <span>Agent</span>
        </button>

        <button
          type="button"
          class="flex h-8 flex-1 items-center justify-center gap-1.5 rounded-md text-xs transition-colors"
          :class="mobileTab === 'preview' ? 'bg-zinc-100 font-semibold text-zinc-900' : 'text-zinc-500 hover:bg-wb-hover hover:text-zinc-800'"
          @click="mobileTab = 'preview'"
        >
          <Eye class="h-3.5 w-3.5" />
          <span>预览</span>
        </button>
      </div>
    </div>

    <Transition name="export-fade">
      <!-- 只有 PDF 需要全屏等待（Chromium 渲染可能几秒）；JSON 是毫秒级序列化，
           给它上遮罩只会闪一下，看上去反而像卡顿，因此只在按钮上转圈。 -->
      <div v-if="exportLoading === 'pdf'" class="fixed inset-0 z-modal flex items-center justify-center bg-wb-scrim/45 px-6 backdrop-blur-sm">
        <div class="w-full max-w-[320px] rounded-2xl border border-zinc-200 bg-white px-6 py-7 text-center shadow-wb-popup">
          <LoaderCircle class="mx-auto h-10 w-10 animate-spin text-zinc-900" />
          <h3 class="mt-4 text-base font-semibold text-zinc-900">正在导出 PDF</h3>
          <p class="mt-2 text-sm leading-6 text-zinc-500">
            正在生成文件，请勿关闭页面。
          </p>
        </div>
      </div>
    </Transition>

    <!-- Confirm Delete Resume Dialog -->
    <ConfirmDialog
      v-model:open="showDeleteConfirm"
      title="确认删除该简历？"
      description="删除后该简历、全部内容及其对话记录将一并删除且无法恢复，确认继续吗？"
      confirm-text="确认删除"
      cancel-text="取消"
      @confirm="confirmDelete"
    />

    <ResumeShareDialog
      v-if="resumeStore.currentResume"
      v-model:open="showShareDialog"
      :resume-id="resumeStore.currentResume.id"
      :resume-title="resumeStore.currentResume.title"
    />

    <ResumeVersionDialog
      v-if="resumeStore.currentResume"
      v-model:open="showVersionDialog"
      :resume-id="resumeStore.currentResume.id"
      :current-data="resumeStore.currentResume.resume_data"
      :revision="resumeStore.currentResume.revision"
      :update-time="resumeStore.currentResume.update_time"
      @restored="onVersionRestored"
    />

    <QuestionDialog :open="questionsDialogOpen" :questions="questionsDialogList" @close="questionsDialogOpen = false" @submit="submitQuestionAnswers" />
    <SaveAsResumeDialog :open="saveAsDialogOpen" :default-title="saveAsTitle" :loading="saveAsLoading" @close="saveAsDialogOpen = false" @confirm="confirmSaveAsNewResume" />
    <InfoLibraryPickerDialog
      v-model:open="infoLibraryPickerOpen"
      :section-key="infoLibraryPickerSection.sectionKey"
      :section-title="infoLibraryPickerSection.sectionTitle"
      :preset-type="infoLibraryPickerSection.presetType"
      :applying="infoLibraryApplying"
      @apply="handleApplyInfoFragments"
      @manage="goToInfoLibraryFromPicker"
    />
  </div>
  <div v-else class="flex h-full w-full flex-col items-center justify-center bg-zinc-50">
    <div class="h-8 w-8 animate-spin rounded-full border-4 border-zinc-200 border-t-zinc-900 mb-4"></div>
    <span class="text-sm font-medium text-zinc-500 tracking-wide">加载简历中...</span>
  </div>
</template>

<style scoped>
/* Slide Right Panel */
.slide-panel-enter-active,
.slide-panel-leave-active {
  transition: transform 0.4s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.4s ease;
}
.slide-panel-enter-from,
.slide-panel-leave-to {
  transform: translateX(100%);
  opacity: 0;
}

.workspace-surface {
  transform-origin: 50% 45%;
  transition: transform 0.5s cubic-bezier(0.16, 1, 0.3, 1), filter 0.45s ease, opacity 0.45s ease;
}

/* 面板分隔线（§6.51）：两端淡出、中段最实，照 WorkBuddy 的分隔线形态。
   用 mask 而不是渐变背景——底色仍是一个可过渡的 background-color，
   悬停换成 --wb-primary 时是平滑变色，而不是整条突变。 */
.splitter-line {
  -webkit-mask-image: linear-gradient(to bottom, transparent, #000 50%, transparent);
  mask-image: linear-gradient(to bottom, transparent, #000 50%, transparent);
}

.apply-success-enter-active,
.apply-success-leave-active { transition: opacity 0.28s ease; }
.apply-success-enter-active > div:last-child { animation: success-pop 0.55s cubic-bezier(0.16, 1, 0.3, 1) both; }
.apply-success-enter-from,
.apply-success-leave-to { opacity: 0; }
.apply-success-ring { animation: success-ring 1.45s ease-out both; }
.apply-success-ring--delay { animation-delay: 0.18s; }

.export-fade-enter-active,
.export-fade-leave-active {
  transition: opacity 0.18s ease;
}
.export-fade-enter-from,
.export-fade-leave-to {
  opacity: 0;
}

@keyframes success-pop {
  from { opacity: 0; transform: translateY(18px) scale(0.88); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
@keyframes success-ring {
  from { opacity: 0.75; transform: scale(0.2); }
  to { opacity: 0; transform: scale(2.2); }
}

@media (prefers-reduced-motion: reduce) {
  .workspace-surface { transition-duration: 0.01ms !important; }
  .apply-success-ring { animation-duration: 0.01ms !important; animation-iteration-count: 1 !important; }
}
</style>
