import { computed, onBeforeUnmount, ref, type ComputedRef } from "vue"

import {
  clearResumeChatMessagesApi,
  decideResumeChatChangeApi,
  getResumeChatMessagesApi,
  isSilentStreamError,
  regenerateResumeChatMessageStreamApi,
  sendResumeChatMessageStreamApi,
  type AiChatAttachment,
  type PendingQuestion,
  type ToolStep,
} from "@/api/ai"
import { useChatStore } from "@/stores/chat"
import { ApiError, isConflictError } from "@/api/request"
import { errorMessage, isAbortError } from "@/utils/errorText"
import type { ChatMessage } from "@/types/chat"

/** 回合种类：首轮发送与重新生成共享同一套流式处理，只有文案与收尾分支不同。 */
type TurnKind = "chat" | "regenerate"

export interface ResumeChatStreamOptions {
  resumeId: ComputedRef<number>
  /** 当前模型是否支持图片输入，决定附件能否提交。 */
  supportsImages: ComputedRef<boolean>
  modelConfigId: ComputedRef<number | null | undefined>
  userModelId: ComputedRef<number | null | undefined>
  /** 发送前的就绪检查；返回 false 表示放弃本次发送（例如简历还没加载完）。 */
  ensureReady: () => Promise<boolean>
  /** 同步：丢弃防抖中的历史快照，避免回合结束后的提交把中间态记进撤销栈。 */
  flushHistory: () => void
  /** 异步：把未落库的编辑写掉，避免模型读到旧简历。 */
  beforeRequest: () => Promise<void>
  /** 用后端返回的最新简历刷新编辑器与撤销栈。 */
  applyResumeSnapshot: () => Promise<void>
  /**
   * 「应用」时把待确认提案合并进当前简历。
   *
   * 不注入的话，应用会把提案那一刻的整包快照写回去——提案之后用户手动补的
   * 内容会被一并回滚，而界面上看不出异常。页面注入后默认走「当前数据 + 全选
   * 变更」；返回 undefined 时退回整包（降级路径，不要静默吞掉）。
   */
  buildMergedResumeData?: (optimizedResumeData: any) => unknown
  /**
   * 「应用」时带上当前简历的版本号。
   *
   * 与编辑器保存共用同一把乐观锁：拿不到（详情还没加载完）就不带，服务端
   * 按「放弃冲突保护」处理，而不是拿一个猜的值去撞。
   */
  currentRevision?: () => number | undefined
  /**
   * 「应用」撞上 409（期间保存/另一标签页已经写过）时的收尾。
   *
   * 由页面负责把本地同步到服务端最新版，让用户可以直接再点一次，而不是
   * 卡在「一直失败」的状态里。
   */
  onRevisionConflict?: () => Promise<void> | void
  onPendingQuestions: (questions: PendingQuestion[]) => void
  onJdOptimized: (messageId: number | null) => void
  onPointsUsed: (points: number, kind: TurnKind) => void
  /** 回合收尾（刷新积分余额等页面级状态）。 */
  onTurnEnd: (sessionId: number | null) => void
  /** 发送前置校验或余额不足失败时把草稿退回输入框，防止长文本与图片丢失。 */
  onRestoreDraft?: (content: string, attachments: AiChatAttachment[]) => void
  /** 确认/取消一条待确认修改之后的额外业务处理（JD 优化的另存弹窗等）。 */
  onDecisionApplied?: (message: ChatMessage, action: "apply" | "reject", response: any) => void
}

const IMAGE_UNSUPPORTED = "当前选择的模型不支持图片输入，请切换到支持多模态的模型后再"

/**
 * 简历对话的流式回合：消息列表、发送、重新生成、确认/取消、清空、新建会话。
 *
 * 抽出来的原因：`send` 与 `regenerate` 原先各自复制了一份「流式回调 + 结果合并 +
 * 待回答问题 + 简历刷新 + 积分提示」，约 100 行逐字重复，改一处漏一处的风险很高。
 * 这里只保留两份真正的差异（会话准备、失败回退），其余收敛到 `settleTurn`。
 *
 * 与页面无关的业务（弹窗、另存、撤销栈）通过 options 回调注入，composable 不反向依赖页面。
 */
export function useResumeChatStream(options: ResumeChatStreamOptions) {
  const chatStore = useChatStore()

  const messages = ref<ChatMessage[]>([])
  const loading = ref(false)
  const error = ref("")
  /** 余额不足（402）时显示站内恢复引导条（前往兑换 / 接入自带模型）。 */
  const insufficientPointsMessage = ref("")
  const loaded = ref(false)
  const decisionLoadingId = ref<number | string | null>(null)
  /** 仅在内部初始化/自动建会话时屏蔽 watch，不挡住用户主动切会话拦截。 */
  const sessionSwitchLock = ref(false)
  /** 本条消息是 /JD匹配 触发时，回合结束后需要引导用户另存。 */
  const jdOptimizeArmed = ref(false)
  /**
   * 当前正在跑的流式回合。切简历或卸载时中断它：否则 reader 会继续把
   * 增量事件写进已经换掉的会话/已经销毁的组件。
   */
  let activeTurn: AbortController | null = null
  let loadSeq = 0

  function isInsufficientPointsError(err: unknown): boolean {
    if (err instanceof ApiError && err.status === 402) return true
    const msg = err instanceof Error ? err.message : ""
    return msg.includes("Flow Points 不足")
  }

  function beginTurn() {
    // 同一时刻只允许一个回合：旧的先断，避免两路 delta 交错；同时作废在途的后台 load，防止旧快照覆盖新气泡。
    activeTurn?.abort()
    ++loadSeq
    const controller = new AbortController()
    activeTurn = controller
    return controller
  }

  /** 中断进行中的回合；状态清理交给调用方（reset 自己会清）。 */
  function cancelTurn() {
    activeTurn?.abort()
    activeTurn = null
    ++loadSeq
  }

  /** 用户主动点击「停止生成」：中断请求、体面结束当前流式气泡，并在后台与服务端对齐会话与已落库消息。 */
  function stopTurn() {
    if (!loading.value) return
    const targetResumeId = options.resumeId.value
    const targetSessionId = activeSessionId.value
    cancelTurn()
    loading.value = false
    sessionSwitchLock.value = false
    const last = messages.value[messages.value.length - 1]
    if (last?.role === "assistant" && last.streaming) {
      last.streaming = false
      if (!last.content && !(last.tool_trace?.length)) {
        messages.value = messages.value.slice(0, -1)
      }
    }
    if (targetResumeId) {
      chatStore.fetchSessions(targetResumeId, { force: true }).catch(() => undefined)
    }
    options.onTurnEnd?.(targetSessionId)
    void load().catch(() => undefined)
  }

  onBeforeUnmount(cancelTurn)

  const activeSessionId = computed(() => chatStore.activeSessionId(options.resumeId.value))

  function upsertToolStep(assistant: ChatMessage | undefined, step: ToolStep) {
    if (!assistant) return
    const trace: ToolStep[] = assistant.tool_trace || (assistant.tool_trace = [])
    const existing = trace.find((item) => item.id === step.id && item.status === "start")
    if (step.status === "start") {
      if (!existing) trace.push({ ...step })
      return
    }
    if (existing) {
      existing.status = "end"
      existing.ok = step.ok
      existing.detail = step.detail
      existing.category = step.category
      existing.duration_ms = step.duration_ms
      return
    }
    trace.push({ ...step })
  }

  /** 四个流式回调在发送/重新生成里完全一致，按气泡下标闭包成一份。 */
  function streamHandlers(assistantIndex: number) {
    const current = () => messages.value[assistantIndex]
    return {
      onDelta: (text: string) => {
        const assistant = current()
        if (assistant) assistant.content += text
      },
      onPhase: (phase: string, text: string) => {
        const assistant = current()
        if (!assistant) return
        Object.assign(assistant, { phase, phaseText: text })
        const trail = assistant.phaseTrail || (assistant.phaseTrail = [])
        if (text && trail[trail.length - 1] !== text) trail.push(text)
      },
      onThinking: (text: string) => {
        const assistant = current()
        if (assistant) assistant.thinking = (assistant.thinking || "") + text
      },
      onTool: (step: ToolStep) => upsertToolStep(current(), step),
    }
  }

  function createAssistant(kind: TurnKind, startedAt: number): ChatMessage {
    return {
      id: kind === "regenerate" ? `assistant-regenerate-${startedAt}` : `assistant-${startedAt}`,
      role: "assistant",
      content: "",
      streaming: true,
      phase: kind === "regenerate" ? "understanding_intent" : "replying",
      phaseText: kind === "regenerate" ? "正在重新理解这条消息" : "正在组织回复",
      phaseTrail: [],
      thinking: "",
      tool_trace: [],
      startedAt,
    }
  }

  /** 回合落地：结果合并、回填用户消息真实 ID、耗时兜底、待回答问题、简历刷新、积分提示。 */
  async function settleTurn(
    response: any,
    assistant: ChatMessage,
    kind: TurnKind,
    startedAt: number,
    userMessage?: ChatMessage,
  ) {
    if (userMessage && response?.user_message_id) {
      userMessage.id = Number(response.user_message_id)
    }
    const saved = response?.assistant_message
    if (assistant && saved) Object.assign(assistant, saved, { streaming: false })
    else if (assistant) assistant.streaming = false
    // 兜底：后端偶发没带 timing 时用本地墙钟补齐，顶部用时不能凭空消失。
    if (assistant && !assistant.timing) assistant.timing = { total_ms: Date.now() - startedAt }

    if (saved?.pending_questions?.length) options.onPendingQuestions(saved.pending_questions)

    if (saved?.action_status === "pending" && jdOptimizeArmed.value) {
      options.onJdOptimized(Number(saved.id) || null)
      jdOptimizeArmed.value = false
    }

    if (response?.resolved_message) {
      const resolved = messages.value.find((item) => item.id === response.resolved_message.id)
      if (resolved) Object.assign(resolved, response.resolved_message)
    }

    if (response?.resume_data) await options.applyResumeSnapshot()

    const points = Number(response?.usage?.points_used || 0)
    if (points > 0) options.onPointsUsed(points, kind)

    loaded.value = true
  }

  async function load() {
    const seq = ++loadSeq
    const targetResumeId = options.resumeId.value
    error.value = ""
    try {
      if (!chatStore.isLoaded(targetResumeId)) await chatStore.fetchSessions(targetResumeId)
      if (seq !== loadSeq || options.resumeId.value !== targetResumeId) return
      const sessionId = activeSessionId.value
      // 还没建过会话（简历刚创建）时不发请求：GET 会在后端凭空建一个空会话，
      // 会话留给第一条消息去创建，标题才能拿到内容。
      const loadedMessages = sessionId
        ? ((await getResumeChatMessagesApi(targetResumeId, sessionId)) as unknown as ChatMessage[])
        : []
      if (seq !== loadSeq || options.resumeId.value !== targetResumeId) return
      messages.value = loadedMessages
      loaded.value = true
      jdOptimizeArmed.value = false
    } catch (err: unknown) {
      if (seq !== loadSeq || options.resumeId.value !== targetResumeId) return
      error.value = errorMessage(err, "对话记录加载失败")
    }
  }

  async function send(content: string, attachments: AiChatAttachment[] = []) {
    if (loading.value) return
    const targetResumeId = options.resumeId.value
    if (!(await options.ensureReady())) return
    if (options.resumeId.value !== targetResumeId) return
    if (attachments.length && !options.supportsImages.value) {
      error.value = `${IMAGE_UNSUPPORTED}发送。`
      return
    }

    options.flushHistory()
    let sessionId = activeSessionId.value
    if (!sessionId) {
      sessionSwitchLock.value = true
      try {
        sessionId = (await chatStore.ensureSession(targetResumeId)).id
      } catch (err: unknown) {
        options.onRestoreDraft?.(content, attachments)
        error.value = errorMessage(err, "创建对话失败，请重试")
        return
      } finally {
        sessionSwitchLock.value = false
      }
      if (options.resumeId.value !== targetResumeId) return
    }

    loading.value = true
    error.value = ""
    insufficientPointsMessage.value = ""
    const controller = beginTurn()
    if (content.trim().startsWith("/JD匹配") || content.trim().startsWith("/JD优化")) jdOptimizeArmed.value = true

    const stamp = Date.now()
    const pendingUser: ChatMessage = { id: `user-${stamp}`, role: "user", content, attachments }
    const pendingAssistant = createAssistant("chat", stamp)
    messages.value.push(pendingUser, pendingAssistant)
    const assistantIndex = messages.value.length - 1

    try {
      await options.beforeRequest()
      if (controller.signal.aborted || options.resumeId.value !== targetResumeId) return
      const response = await sendResumeChatMessageStreamApi(targetResumeId, {
        content,
        attachments,
        model_config_id: options.modelConfigId.value,
        user_model_id: options.userModelId.value,
        session_id: sessionId,
      }, { ...streamHandlers(assistantIndex), signal: controller.signal })
      if (controller.signal.aborted || options.resumeId.value !== targetResumeId) return
      await settleTurn(response, messages.value[assistantIndex], "chat", stamp, pendingUser)
    } catch (err: unknown) {
      if (isAbortError(err) || options.resumeId.value !== targetResumeId) return
      const assistant = messages.value[assistantIndex]
      if (assistant) assistant.streaming = false
      // 一个字都没吐出来就失败：撤掉空白助手气泡；如果是余额不足/前置校验拦下（用户消息未入库），一并撤回并把草稿还给输入框。
      const noReplyYet = !assistant?.content && !(assistant?.tool_trace?.length)
      if (noReplyYet) {
        const dropIds = new Set<number | string>([pendingAssistant.id])
        if (isInsufficientPointsError(err)) {
          dropIds.add(pendingUser.id)
          insufficientPointsMessage.value = errorMessage(err, "Flow Points 余额不足，请先兑换点数或配置自带模型")
          options.onRestoreDraft?.(content, attachments)
        }
        messages.value = messages.value.filter((item) => !dropIds.has(item.id))
      }
      error.value = isSilentStreamError(err) || isInsufficientPointsError(err) ? "" : errorMessage(err, "AI 对话失败")
    } finally {
      // 被新一轮或切简历中断时，收尾交给接管方，别覆盖它的状态。
      if (activeTurn === controller) {
        activeTurn = null
        loading.value = false
        if (sessionId) {
          // 会话标题/预览/排序由后端维护（首条消息自动命名），回合结束后同步一次。
          chatStore.touchSession(targetResumeId, sessionId)
          chatStore.fetchSessions(targetResumeId, { force: true }).catch(() => undefined)
        }
        options.onTurnEnd(sessionId)
      }
    }
  }

  async function regenerate(message?: ChatMessage, overrideContent?: string, overrideAttachments?: AiChatAttachment[]) {
    if (loading.value) return
    if (!(await options.ensureReady())) return

    let userIndex = -1
    if (message) {
      userIndex = messages.value.findIndex((item) => item.id === message.id)
    } else {
      for (let index = messages.value.length - 1; index >= 0; index -= 1) {
        if (messages.value[index]?.role === "user") {
          userIndex = index
          break
        }
      }
    }
    if (userIndex < 0) return

    const userMessage = messages.value[userIndex]
    if (!userMessage || userMessage.role !== "user") return
    const content = String(overrideContent ?? userMessage.content ?? "").trim()
    const attachments = overrideAttachments ? [...overrideAttachments] : [...(userMessage.attachments || [])]
    if (!content && !attachments.length) return
    if (attachments.length && !options.supportsImages.value) {
      error.value = `${IMAGE_UNSUPPORTED}重新生成。`
      return
    }

    // 还没落库的那条消息没有 id 可重生成，退化成「重发」：先摘掉它再走 send。
    const numericId = Number(userMessage.id)
    const hasPersistedMessage = Number.isFinite(numericId) && !String(userMessage.id).startsWith("user-")
    if (!hasPersistedMessage) {
      messages.value = messages.value.slice(0, userIndex)
      error.value = ""
      await send(content || "请结合我上传的图片分析简历。", attachments)
      return
    }

    const targetResumeId = options.resumeId.value
    options.flushHistory()
    loading.value = true
    error.value = ""
    insufficientPointsMessage.value = ""
    const controller = beginTurn()
    if (content.trim().startsWith("/JD匹配") || content.trim().startsWith("/JD优化")) jdOptimizeArmed.value = true
    userMessage.content = content || "请结合我上传的图片分析简历。"
    userMessage.attachments = attachments
    messages.value = messages.value.slice(0, userIndex + 1)

    const startedAt = Date.now()
    const pendingAssistant = createAssistant("regenerate", startedAt)
    messages.value.push(pendingAssistant)
    const assistantIndex = messages.value.length - 1
    const targetSessionId = activeSessionId.value

    try {
      await options.beforeRequest()
      if (controller.signal.aborted || options.resumeId.value !== targetResumeId) return
      const response = await regenerateResumeChatMessageStreamApi(targetResumeId, numericId, {
        content: content || "请结合我上传的图片分析简历。",
        attachments,
        model_config_id: options.modelConfigId.value,
        user_model_id: options.userModelId.value,
        session_id: targetSessionId,
      }, { ...streamHandlers(assistantIndex), signal: controller.signal })
      if (controller.signal.aborted || options.resumeId.value !== targetResumeId) return
      await settleTurn(response, messages.value[assistantIndex], "regenerate", startedAt, userMessage)
    } catch (err: unknown) {
      if (isAbortError(err) || options.resumeId.value !== targetResumeId) return
      // 重新生成会截断后续气泡，本地状态已不可信，直接以服务端为准重载。
      await load().catch(() => undefined)
      if (isInsufficientPointsError(err)) {
        insufficientPointsMessage.value = errorMessage(err, "Flow Points 余额不足，请先兑换点数或配置自带模型")
      } else {
        error.value = isSilentStreamError(err) ? "" : errorMessage(err, "重新发送失败")
      }
    } finally {
      if (activeTurn === controller) {
        activeTurn = null
        loading.value = false
        if (targetSessionId) {
          chatStore.fetchSessions(targetResumeId, { force: true }).catch(() => undefined)
        }
        options.onTurnEnd(targetSessionId)
      }
    }
  }

  async function decide(message: ChatMessage, action: "apply" | "reject", mergedResumeData?: any) {
    if (!message?.id || decisionLoadingId.value !== null) return
    const targetResumeId = options.resumeId.value
    if (action === "apply") options.flushHistory()
    // 主按钮的语义是「全部采纳」，但基准必须是**当前**简历而不是提案时的快照：
    // 显式传入（审阅台逐条勾选）优先，否则现场算合并结果。
    const merged =
      action === "apply" && mergedResumeData === undefined && message.optimized_resume_data
        ? options.buildMergedResumeData?.(message.optimized_resume_data)
        : mergedResumeData
    // 不提前把 action_status 改成 "applying"：否则 latestPendingId 与审阅态会立即失效、
    // 卡片闪出「已有更新版本」，且失败回滚时会清掉审阅台的勾选与微调。提交态完全由 decisionLoadingId 承载。
    decisionLoadingId.value = message.id
    error.value = ""
    try {
      const response: any = await decideResumeChatChangeApi(
        targetResumeId,
        Number(message.id),
        action,
        merged,
        action === "apply" ? options.currentRevision?.() : undefined,
      )
      if (options.resumeId.value !== targetResumeId) return
      if (response?.assistant_message) Object.assign(message, response.assistant_message)
      if (action === "apply" && response?.resume_data) await options.applyResumeSnapshot()
      if (options.resumeId.value !== targetResumeId) return
      options.onDecisionApplied?.(message, action, response)
    } catch (err: unknown) {
      if (isConflictError(err)) {
        // 写入撞车：先把本地同步到最新版，否则用户重试还是同一个旧版本号。
        await options.onRevisionConflict?.()
        error.value = "简历已在别处更新，已同步最新内容，请重新应用"
      } else {
        error.value = errorMessage(err, action === "apply" ? "修改写入失败" : "取消修改失败")
      }
    } finally {
      decisionLoadingId.value = null
    }
  }

  async function clear() {
    // 清空时先断流：否则被清掉的那条气泡还会继续接收 delta。
    cancelTurn()
    loading.value = false
    error.value = ""
    const sessionId = activeSessionId.value
    if (!sessionId) {
      messages.value = []
      loaded.value = true
      return
    }
    try {
      await clearResumeChatMessagesApi(options.resumeId.value, sessionId)
      messages.value = []
      loaded.value = true
      chatStore.fetchSessions(options.resumeId.value, { force: true }).catch(() => undefined)
    } catch (err: unknown) {
      error.value = errorMessage(err, "清除对话记录失败")
    }
  }

  /** 面板里的「新对话」：开一条新会话（侧栏同步出现，首条消息自动命名）。 */
  async function startNewSession() {
    if (loading.value) return
    error.value = ""
    try {
      await chatStore.createSession(options.resumeId.value)
      messages.value = []
      loaded.value = true
    } catch (err: unknown) {
      error.value = errorMessage(err, "新建对话失败，请重试")
    }
  }

  /** 切换到另一份简历时清空本地状态（组件不会重新挂载）。 */
  function reset() {
    // 先断流：否则进行中的回合会把增量写进刚清空的消息列表。
    cancelTurn()
    messages.value = []
    loading.value = false
    loaded.value = false
    error.value = ""
    insufficientPointsMessage.value = ""
    decisionLoadingId.value = null
    sessionSwitchLock.value = false
    jdOptimizeArmed.value = false
  }

  return {
    messages,
    loading,
    error,
    insufficientPointsMessage,
    loaded,
    decisionLoadingId,
    sessionSwitchLock,
    activeSessionId,
    load,
    send,
    regenerate,
    stopTurn,
    decide,
    clear,
    startNewSession,
    reset,
  }
}
