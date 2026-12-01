<script setup lang="ts">
import { computed, ref } from "vue"
import PreviewToolbar from "./PreviewToolbar.vue"
import PdfPreviewFrame from "./PdfPreviewFrame.vue"
import PreviewFrame from "./PreviewFrame.vue"

// html 用于编辑时快速预览，pdfBlob 用于逐像素对齐真实导出的 PDF 精确预览。
const props = withDefaults(
  defineProps<{
    html?: string
    pdfBlob?: Blob | null
    scale: number
    autoFit?: boolean
    mode?: "html" | "pdf"
    showModeToggle?: boolean
    pdfLoading?: boolean
    pdfError?: string
    showOnePageFit?: boolean
  }>(),
  {
    mode: "html",
    showModeToggle: false,
    pdfLoading: false,
    pdfError: "",
    showOnePageFit: false,
  },
)

const emit = defineEmits<{
  zoomIn: []
  zoomOut: []
  fit: []
  "update:mode": [mode: "html" | "pdf"]
  refreshPdf: []
  fitOnePage: []
}>()

const htmlPageCount = ref(1)
const pdfPageCount = ref(0)

const activeMode = computed<"html" | "pdf">(() => {
  if (props.showModeToggle) return props.mode
  return props.html ? "html" : "pdf"
})

const currentPageCount = computed(() => {
  if (activeMode.value === "pdf") return pdfPageCount.value || undefined
  return props.html ? htmlPageCount.value : undefined
})

function handleWheel(event: WheelEvent) {
  if (!event.ctrlKey && !event.metaKey) return
  event.preventDefault()
  if (event.deltaY < 0) emit("zoomIn")
  else emit("zoomOut")
}
</script>
<template>
  <section class="flex min-w-0 flex-1 flex-col overflow-hidden" @wheel="handleWheel">
    <PreviewToolbar
      :scale="scale"
      :auto-fit="autoFit"
      :page-count="currentPageCount"
      :mode="activeMode"
      :show-mode-toggle="showModeToggle"
      :pdf-loading="pdfLoading"
      :show-one-page-fit="showOnePageFit"
      @zoom-in="$emit('zoomIn')"
      @zoom-out="$emit('zoomOut')"
      @fit="$emit('fit')"
      @update:mode="$emit('update:mode', $event)"
      @refresh-pdf="$emit('refreshPdf')"
      @fit-one-page="$emit('fitOnePage')"
    />
    <PreviewFrame
      v-if="activeMode === 'html'"
      :html="html || ''"
      :scale="scale"
      @page-count-change="htmlPageCount = $event"
    />
    <PdfPreviewFrame
      v-else
      :pdf-blob="pdfBlob || null"
      :scale="scale"
      :external-loading="pdfLoading"
      :external-error="pdfError"
      @page-count-change="pdfPageCount = $event"
      @retry="$emit('refreshPdf')"
    />
  </section>
</template>
