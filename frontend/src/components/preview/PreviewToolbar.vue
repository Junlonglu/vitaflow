<script setup lang="ts">
import { computed } from "vue"
import { Maximize2, Minimize2, RefreshCw, ZoomIn, ZoomOut } from "lucide-vue-next"

const props = withDefaults(
  defineProps<{
    scale: number
    autoFit?: boolean
    pageCount?: number
    mode?: "html" | "pdf"
    showModeToggle?: boolean
    pdfLoading?: boolean
    showOnePageFit?: boolean
  }>(),
  {
    mode: "html",
    showModeToggle: false,
    pdfLoading: false,
    showOnePageFit: false,
  },
)
defineEmits<{
  zoomIn: []
  zoomOut: []
  fit: []
  "update:mode": [mode: "html" | "pdf"]
  refreshPdf: []
  fitOnePage: []
}>()

const percent = computed(() => Math.round(props.scale * 100))
</script>

<template>
  <div class="@container flex h-12 shrink-0 items-center justify-between gap-2 border-b border-zinc-200 bg-white px-3 md:px-4">
    <div class="flex min-w-0 flex-1 items-center gap-1.5 overflow-hidden @[560px]:gap-2">
      <div
        v-if="showModeToggle"
        role="tablist"
        aria-label="预览模式"
        class="inline-flex shrink-0 items-center rounded-lg bg-zinc-100 p-0.5 text-xs"
      >
        <button
          type="button"
          role="tab"
          :aria-selected="mode === 'html'"
          class="rounded-md px-2 py-1 font-medium transition-colors whitespace-nowrap"
          :class="mode === 'html' ? 'bg-white text-zinc-900 shadow-xs' : 'text-zinc-500 hover:text-zinc-800'"
          @click="$emit('update:mode', 'html')"
        >
          HTML<span class="hidden @[560px]:inline"> 实时</span>
        </button>
        <button
          type="button"
          role="tab"
          :aria-selected="mode === 'pdf'"
          class="rounded-md px-2 py-1 font-medium transition-colors whitespace-nowrap"
          :class="mode === 'pdf' ? 'bg-white text-zinc-900 shadow-xs' : 'text-zinc-500 hover:text-zinc-800'"
          @click="$emit('update:mode', 'pdf')"
        >
          PDF<span class="hidden @[560px]:inline"> 精确</span>
        </button>
      </div>
      <span v-else class="text-[13px] font-medium text-zinc-500 whitespace-nowrap">简历预览</span>
      <span v-if="pageCount" class="shrink-0 rounded bg-zinc-100 px-1.5 py-0.5 text-xs font-medium tabular-nums text-zinc-600 whitespace-nowrap">共 {{ pageCount }} 页</span>
      <button
        v-if="showOnePageFit && pageCount && pageCount > 1"
        type="button"
        class="inline-flex h-7 shrink-0 items-center gap-1 rounded-md border border-amber-200 bg-amber-50 px-2 text-xs font-medium text-amber-800 transition-colors hover:bg-amber-100 whitespace-nowrap"
        title="自动收紧行高、页边距与模块间距，快速压回一页（可随时撤销）"
        @click="$emit('fitOnePage')"
      >
        <Minimize2 class="h-3 w-3 shrink-0" />
        <span>一键一页</span>
      </button>
      <button
        v-if="showModeToggle && mode === 'pdf'"
        type="button"
        class="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-zinc-500 transition-colors hover:bg-zinc-100 hover:text-zinc-900 disabled:opacity-40"
        :disabled="pdfLoading"
        title="重新生成精确 PDF 预览"
        aria-label="重新生成精确 PDF 预览"
        @click="$emit('refreshPdf')"
      >
        <RefreshCw class="h-3.5 w-3.5" :class="{ 'animate-spin': pdfLoading }" stroke-width="1.75" />
      </button>
      <span class="hidden truncate text-xs font-normal tabular-nums text-zinc-400 @[700px]:inline">A4 · 210 × 297mm</span>
    </div>
    <div class="flex shrink-0 items-center gap-0.5">
      <button
        type="button"
        class="flex h-7 w-7 items-center justify-center rounded-md text-zinc-500 transition-colors hover:bg-zinc-100 hover:text-zinc-900 active:scale-95 disabled:opacity-30 disabled:hover:bg-transparent"
        :disabled="scale <= 0.4"
        aria-label="缩小预览"
        @click="$emit('zoomOut')"
      >
        <ZoomOut class="h-4 w-4" stroke-width="1.75" />
      </button>
      <span class="w-10 text-center text-xs font-medium tabular-nums text-zinc-500 @[560px]:w-11">{{ percent }}%</span>
      <button
        type="button"
        class="flex h-7 w-7 items-center justify-center rounded-md text-zinc-500 transition-colors hover:bg-zinc-100 hover:text-zinc-900 active:scale-95 disabled:opacity-30 disabled:hover:bg-transparent"
        :disabled="scale >= 1.5"
        aria-label="放大预览"
        @click="$emit('zoomIn')"
      >
        <ZoomIn class="h-4 w-4" stroke-width="1.75" />
      </button>
      <span class="mx-1 h-4 w-px bg-zinc-200"></span>
      <button
        type="button"
        class="flex h-7 items-center gap-1.5 rounded-md px-2 text-xs font-medium transition-colors whitespace-nowrap"
        :class="autoFit ? 'bg-zinc-100 text-zinc-900' : 'text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800'"
        :aria-pressed="autoFit ? 'true' : 'false'"
        aria-label="适应宽度"
        title="适应宽度"
        @click="$emit('fit')"
      >
        <Maximize2 class="h-3.5 w-3.5" stroke-width="1.75" />
        <span class="hidden @[560px]:inline">适应宽度</span>
      </button>
    </div>
  </div>
</template>
