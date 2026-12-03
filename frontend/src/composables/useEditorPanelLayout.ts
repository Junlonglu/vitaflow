import { computed, onMounted, onUnmounted, ref, watch, type Ref } from "vue"

const PANEL_STORAGE_KEY = "vitaflow_editor_panel_width"
const PANEL_MIN = 400
const PANEL_DEFAULT_MIN = 520
const PANEL_MAX = 1000
const PANEL_RATIO = 0.52
const PREVIEW_MIN_WIDTH = 380
const SPLITTER_WIDTH = 16
const COMPACT_WIDTH = 900

export interface UseEditorPanelLayoutOptions {
  workspaceRef: Ref<HTMLElement | null>
  onCompactChange?: (compact: boolean) => void
}

/** 编辑器主工作区布局：容器级紧凑模式（ResizeObserver）、左栏拖拽调宽与 localStorage 记忆。 */
export function useEditorPanelLayout(options: UseEditorPanelLayoutOptions) {
  const { workspaceRef, onCompactChange } = options
  const isMobile = ref(false)
  const leftPanelWidth = ref(560)
  const isResizing = ref(false)
  const isWide = computed(() => !isMobile.value && leftPanelWidth.value >= 800)

  let resizeHandler: (() => void) | null = null
  let activeResizeCleanup: (() => void) | null = null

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

  function syncWidth() {
    const saved = savedPanelWidth()
    leftPanelWidth.value = saved ? clampPanelWidth(saved) : preferredPanelWidth()
  }

  function applyCompact(compact: boolean) {
    if (compact === isMobile.value) return
    if (compact) activeResizeCleanup?.()
    isMobile.value = compact
    onCompactChange?.(compact)
  }

  // 根容器带 v-if（等待简历加载），需 watch ref 落地后再挂 ResizeObserver。
  watch(
    workspaceRef,
    (el, _prev, onCleanup) => {
      if (!el) return
      const update = (width: number) => {
        // 容器尚未完成布局或暂时隐藏时宽度为 0，不能据此误切紧凑模式覆盖桌面 mainMode。
        if (!Number.isFinite(width) || width <= 0) return
        applyCompact(width < COMPACT_WIDTH)
        if (!isMobile.value) syncWidth()
      }
      if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(([entry]) => {
          if (!entry) return
          update(entry.contentRect.width)
        })
        ro.observe(el)
        onCleanup(() => ro.disconnect())
      }
      update(el.clientWidth)
    },
    { immediate: true, flush: "post" },
  )

  function startResize(e: MouseEvent) {
    e.preventDefault()
    activeResizeCleanup?.()
    isResizing.value = true
    document.body.style.cursor = "col-resize"
    document.body.style.userSelect = "none"

    const startX = e.clientX
    const startWidth = leftPanelWidth.value

    function cleanup(persist: boolean) {
      isResizing.value = false
      document.body.style.cursor = ""
      document.body.style.userSelect = ""
      document.removeEventListener("mousemove", onMouseMove)
      document.removeEventListener("mouseup", onMouseUp)
      window.removeEventListener("blur", onMouseUp)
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

    function onMouseMove(ev: MouseEvent) {
      if (!isResizing.value) return
      if (ev.buttons === 0) {
        onMouseUp()
        return
      }
      leftPanelWidth.value = clampPanelWidth(startWidth + (ev.clientX - startX))
    }

    activeResizeCleanup = () => cleanup(false)
    document.addEventListener("mousemove", onMouseMove)
    document.addEventListener("mouseup", onMouseUp)
    window.addEventListener("blur", onMouseUp)
  }

  onMounted(() => {
    syncWidth()
    resizeHandler = () => {
      if (!isMobile.value) syncWidth()
    }
    window.addEventListener("resize", resizeHandler)
  })

  onUnmounted(() => {
    if (resizeHandler) window.removeEventListener("resize", resizeHandler)
    activeResizeCleanup?.()
  })

  return {
    isMobile,
    leftPanelWidth,
    isWide,
    isResizing,
    startResize,
    cancelActiveResize: () => activeResizeCleanup?.(),
  }
}
