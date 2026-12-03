import { onBeforeUnmount, onMounted, onUnmounted, ref, type Ref } from "vue"
import { API_BASE_URL, isConflictError } from "@/api/request"
import { useEditorStore } from "@/stores/editor"
import { useResumeStore } from "@/stores/resume"
import type { ResumeItem } from "@/types/resume"
import { showGlobalToast } from "@/utils/toast"
import { useWorkspaceBridge } from "@/composables/useWorkspaceBridge"

export const CONFLICT_GUARD_MESSAGE = "请先处理顶部的保存冲突后再操作"

export interface SaveConflictState {
  latestRevision: number | null
  message: string
}

export interface UseResumeAutoSaveOptions {
  resumeId: Ref<number>
  refreshPreviewLatest: () => Promise<void>
  commitEditorHistory: (label?: string) => void
  cancelHistoryCommit: () => void
  flushHistoryCommit: () => void
}

/**
 * 简历自动保存与 409 乐观锁冲突处理。
 *
 * 串行化 PUT 请求并对比发送前后的内容指纹，避免在途打字被旧响应误标「已保存」；
 * 同时接管失焦快存、切后台兜底、关页 keepalive 落库与 beforeunload 拦截。
 */
export function useResumeAutoSave(options: UseResumeAutoSaveOptions) {
  const resumeStore = useResumeStore()
  const editor = useEditorStore()
  const { registerFlushSave, clearFlushSave } = useWorkspaceBridge()

  const saveConflict = ref<SaveConflictState | null>(null)
  const resolvingConflict = ref(false)
  let unmounted = false
  let focusOutTimer: ReturnType<typeof setTimeout> | undefined
  let saveDebounceTimer: ReturnType<typeof setTimeout> | undefined
  let saveChain: Promise<unknown> = Promise.resolve()

  function contentFingerprint(resume: ResumeItem) {
    return JSON.stringify([
      resume.title,
      resume.language,
      resume.template_id,
      resume.resume_data,
      resume.template_config,
    ])
  }

  function guardSaveConflict(): boolean {
    if (!saveConflict.value) return false
    showGlobalToast(CONFLICT_GUARD_MESSAGE, "error")
    return true
  }

  function buildSavePayload(resume: ResumeItem, opts: { expectRevision?: boolean } = {}) {
    const config = resume.template_config
    const payload: Record<string, unknown> = {
      title: resume.title,
      language: resume.language,
      resume_data: resume.resume_data,
      template_id: config.template_id,
      template_config: config,
    }
    if (opts.expectRevision !== false && typeof resume.revision === "number") {
      payload.expect_revision = resume.revision
    }
    return payload
  }

  async function performSave(opts: { refreshPreview?: boolean; force?: boolean } = {}) {
    const target = resumeStore.currentResume
    if (!target || target.id !== options.resumeId.value) return
    const { refreshPreview = true, force = false } = opts
    // 冲突未解决时不自动重试：抛错而非静默成功，避免调用方误以为已落库。
    if (saveConflict.value && !force) throw new Error(CONFLICT_GUARD_MESSAGE)
    const targetId = target.id
    // 模板选择器只改 template_config，落库前把 template_id 对齐，避免两个字段各说各话。
    target.template_id = target.template_config.template_id
    const payload = buildSavePayload(target, { expectRevision: !force })
    const sentFingerprint = contentFingerprint(target)
    if (!unmounted) {
      editor.saveError = false
      editor.setSaving(true)
    }
    try {
      await resumeStore.updateResume(payload, targetId)
      // 有在途编辑（或已经切走简历 / 组件已卸载）时不刷新预览、也不置「已保存」：预览拿的是
      // 服务端的旧快照，刷了反而倒退；saved 保持 false，既有的防抖会再存一次。
      if (
        unmounted ||
        resumeStore.currentResume?.id !== targetId ||
        contentFingerprint(resumeStore.currentResume) !== sentFingerprint
      ) {
        return
      }
      if (refreshPreview) await options.refreshPreviewLatest()
      if (unmounted || resumeStore.currentResume?.id !== targetId) return
      editor.setSaved(true)
    } catch (error) {
      if (!unmounted && resumeStore.currentResume?.id === targetId) {
        if (isConflictError(error)) {
          const latest = Number((error.data as { latest_revision?: unknown } | null)?.latest_revision)
          saveConflict.value = {
            latestRevision: Number.isFinite(latest) ? latest : null,
            message: error.message,
          }
          // 数据没坏，只是需要用户决定用哪一版，别把状态条打成「保存失败」。
          editor.saveError = false
        } else {
          editor.saveError = true
        }
      }
      throw error
    } finally {
      if (!unmounted && resumeStore.currentResume?.id === targetId) {
        editor.setSaving(false)
      }
    }
  }

  function save(opts: { refreshPreview?: boolean; force?: boolean } = {}) {
    saveChain = saveChain.catch(() => undefined).then(() => performSave(opts))
    return saveChain
  }

  function debouncedSave() {
    if (saveDebounceTimer) clearTimeout(saveDebounceTimer)
    saveDebounceTimer = setTimeout(() => {
      saveDebounceTimer = undefined
      void save().catch(() => undefined)
    }, 1500)
  }

  function cancelDebouncedSave() {
    if (saveDebounceTimer) {
      clearTimeout(saveDebounceTimer)
      saveDebounceTimer = undefined
    }
    if (focusOutTimer) {
      clearTimeout(focusOutTimer)
      focusOutTimer = undefined
    }
  }

  /** 冲突出口 A：放弃本地改动，以服务端最新版为准。 */
  async function loadLatestResumeFromServer() {
    if (!resumeStore.currentResume || resolvingConflict.value) return
    resolvingConflict.value = true
    const targetId = options.resumeId.value
    cancelDebouncedSave()
    options.cancelHistoryCommit()
    try {
      await saveChain.catch(() => undefined)
      if (unmounted || options.resumeId.value !== targetId) return
      await resumeStore.fetchResumeDetail(targetId)
      if (unmounted || options.resumeId.value !== targetId || resumeStore.currentResume?.id !== targetId) return
      options.commitEditorHistory("载入最新版本")
      editor.setSaved(true)
      saveConflict.value = null
      if (!resumeStore.resumeData?.layout.section_order.includes(editor.currentSection)) {
        editor.setCurrentSection("basics")
      }
      showGlobalToast("已载入最新版本", "success")
    } catch {
      if (!unmounted && options.resumeId.value === targetId) {
        showGlobalToast("载入最新版本失败，请刷新页面重试", "error")
      }
    } finally {
      resolvingConflict.value = false
    }
  }

  /** 冲突出口 B：用户明确要求用本地版本覆盖远端（会写出一条新版本）。 */
  function keepLocalResume() {
    if (!resumeStore.currentResume || resolvingConflict.value) return
    resolvingConflict.value = true
    saveConflict.value = null
    editor.saveError = false
    editor.setSaved(false)
    void save({ force: true })
      .then(() => showGlobalToast("已用本地版本覆盖", "success"))
      .catch(() => showGlobalToast("保存失败，请稍后重试", "error"))
      .finally(() => {
        resolvingConflict.value = false
      })
  }

  async function flushPendingSave() {
    cancelDebouncedSave()
    options.flushHistoryCommit()
    // 冲突未解决：自动保存已暂停，这里也不重试（重试只会再撞一次）。关页时由
    // beforeunload 拦一下，让用户知道有未保存的改动。
    if (saveConflict.value) return
    if (!editor.saved) await save({ refreshPreview: false })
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

  function handleHideSave() {
    if (document.visibilityState !== "hidden" || editor.saved) return
    void flushPendingSave().catch(() => undefined)
  }

  /**
   * 刷新 / 关标签页的最后一道兜底：路由守卫拦不住 F5。
   * 体积超过 60KB 就放弃（keepalive 配额约 64KB，截断请求体会把简历存坏）。
   */
  function handlePageHide() {
    if (editor.saved || saveConflict.value) return
    const resume = resumeStore.currentResume
    const token = localStorage.getItem("vitaflow_token")
    if (!resume || resume.id !== options.resumeId.value || !token) return
    const body = JSON.stringify(buildSavePayload(resume, { expectRevision: true }))
    if (new Blob([body]).size > 60000) return
    void fetch(`${API_BASE_URL}/resumes/${resume.id}`, {
      method: "PUT",
      keepalive: true,
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body,
    }).catch(() => undefined)
  }

  function handleBeforeUnload(event: BeforeUnloadEvent) {
    if (!saveConflict.value && !editor.saveError && editor.saved) return
    event.preventDefault()
    event.returnValue = ""
  }

  onMounted(() => {
    registerFlushSave(flushPendingSave)
    // 切到后台先存一次：移动端切走后随时可能被回收，比 pagehide 更早也更可靠。
    document.addEventListener("visibilitychange", handleHideSave)
    window.addEventListener("pagehide", handlePageHide)
    window.addEventListener("beforeunload", handleBeforeUnload)
  })

  onBeforeUnmount(() => {
    unmounted = true
    if (!editor.saved) void flushPendingSave().catch(() => undefined)
    clearFlushSave(flushPendingSave)
    cancelDebouncedSave()
    editor.setSaving(false)
  })

  onUnmounted(() => {
    document.removeEventListener("visibilitychange", handleHideSave)
    window.removeEventListener("pagehide", handlePageHide)
    window.removeEventListener("beforeunload", handleBeforeUnload)
  })

  return {
    saveConflict,
    resolvingConflict,
    guardSaveConflict,
    save,
    debouncedSave,
    cancelDebouncedSave,
    loadLatestResumeFromServer,
    keepLocalResume,
    flushPendingSave,
    handleFocusOut,
  }
}
