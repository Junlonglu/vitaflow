<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from "vue"
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  Download,
  FileJson,
  FileText,
  History,
  LayoutTemplate,
  LoaderCircle,
  Menu,
  MoreHorizontal,
  PanelLeft,
  Pencil,
  Redo2,
  Save,
  Settings,
  Share2,
  Trash2,
  Undo2,
  X,
} from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import ActionMenu from "@/components/ui/dropdown/ActionMenu.vue"
import FlowPointIcon from "@/components/ui/FlowPointIcon.vue"
import { RESUME_TITLE_MAX } from "@/types/resume"

const props = defineProps<{
  title: string
  isMobile: boolean
  saving: boolean
  saved: boolean
  saveError: boolean
  hasConflict: boolean
  applyingHistory: boolean
  canUndo: boolean
  canRedo: boolean
  flowPointBalance: number | null
  exportLoading: "" | "pdf" | "json"
}>()

const emit = defineEmits<{
  "update:title": [value: string]
  titleInput: []
  openDrawer: []
  retrySave: []
  undo: []
  redo: []
  goToAiRecords: []
  openTemplate: []
  openStyle: []
  openVersions: []
  openShare: []
  export: [kind: "pdf" | "json"]
  deleteResume: []
}>()

const mobileMenuOpen = ref(false)
const mobileMenuRef = ref<HTMLElement | null>(null)
const mobileMenuTriggerRef = ref<HTMLElement | null>(null)

const exportMenuItems = [
  { key: "pdf", label: "导出 PDF", icon: FileText },
  { key: "json", label: "导出 JSON", icon: FileJson },
]

const moreActionItems = [
  { key: "delete", label: "删除当前简历", icon: Trash2, danger: true },
]

function onTitleInput(event: Event) {
  emit("update:title", (event.target as HTMLInputElement).value)
  emit("titleInput")
}

function handleExportSelect(key: string) {
  emit("export", key === "json" ? "json" : "pdf")
}

function handleMoreActionSelect(key: string) {
  if (key === "delete") emit("deleteResume")
}

function runMobileAction(action: () => void) {
  mobileMenuOpen.value = false
  action()
}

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

watch(
  () => props.isMobile,
  (mobile) => {
    if (!mobile) mobileMenuOpen.value = false
  },
)

onMounted(() => {
  window.addEventListener("keydown", handleMobileMenuEscape)
  document.addEventListener("pointerdown", handleMobileMenuOutside)
})

onUnmounted(() => {
  window.removeEventListener("keydown", handleMobileMenuEscape)
  document.removeEventListener("pointerdown", handleMobileMenuOutside)
})
</script>

<template>
  <header class="flex h-14 md:h-16 shrink-0 items-center gap-1.5 md:gap-4 border-b border-zinc-200/60 bg-white/80 backdrop-blur-md px-2 md:px-6 relative z-sticky">
    <Button
      size="icon"
      variant="ghost"
      class="md:hidden h-8 w-8 shrink-0 text-zinc-500 hover:text-zinc-900 rounded-lg hover:bg-zinc-100"
      aria-label="打开侧栏"
      @click="emit('openDrawer')"
    >
      <PanelLeft class="h-4 w-4" />
    </Button>

    <div class="flex items-center gap-1.5 md:gap-3 flex-1 min-w-0">
      <div class="group relative inline-grid items-center min-w-[40px] max-w-[140px] sm:max-w-[400px]">
        <span class="col-start-1 row-start-1 invisible whitespace-pre pl-1 md:pl-2 pr-6 md:pr-8 py-1 border border-transparent text-[14px] sm:text-[18px] font-semibold tracking-tight overflow-hidden">{{ title || '无标题简历' }}</span>
        <input
          :value="title"
          placeholder="无标题简历"
          size="1"
          :maxlength="RESUME_TITLE_MAX"
          class="peer col-start-1 row-start-1 w-full min-w-0 border border-transparent bg-transparent pl-1 pr-6 md:pl-2 md:pr-8 py-1 text-[14px] sm:text-[18px] font-semibold tracking-tight text-zinc-900 hover:border-zinc-200 hover:bg-wb-hover focus:border-zinc-900 focus:bg-white transition-colors outline-none rounded-md truncate"
          @input="onTitleInput"
        />
        <Pencil class="absolute right-1.5 md:right-2.5 h-3.5 w-3.5 text-zinc-400 pointer-events-none opacity-40 transition-opacity group-hover:opacity-100 peer-focus:opacity-0" />
      </div>
      <button
        v-if="saveError"
        type="button"
        class="flex shrink-0 items-center gap-1 md:gap-1.5 rounded-md px-1.5 py-0.5 text-xs font-medium text-red-600 transition-colors hover:bg-red-50 whitespace-nowrap"
        title="点击重试保存"
        @click="emit('retrySave')"
      >
        <AlertCircle class="h-3.5 w-3.5 shrink-0" />
        <span class="hidden sm:inline">保存失败，点击重试</span>
      </button>
      <div
        v-else
        class="flex shrink-0 items-center gap-1 md:gap-1.5 text-xs font-medium transition-colors whitespace-nowrap"
        :class="saving || hasConflict || !saved ? 'text-amber-600' : 'text-zinc-500'"
      >
        <Save v-if="saving" class="h-3 w-3 md:h-3.5 md:w-3.5 animate-pulse shrink-0" />
        <AlertCircle v-else-if="hasConflict" class="h-3 w-3 md:h-3.5 md:w-3.5 shrink-0" />
        <span v-else-if="!saved" class="h-2 w-2 rounded-full bg-amber-500 shrink-0" aria-hidden="true"></span>
        <CheckCircle2 v-else class="h-3 w-3 md:h-3.5 md:w-3.5 shrink-0 text-emerald-500" />
        <span class="hidden sm:inline">
          {{ saving ? "保存中..." : hasConflict ? "保存已暂停（存在冲突）" : !saved ? "有未保存改动" : "已自动保存" }}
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
          :disabled="applyingHistory || !canUndo"
          aria-label="撤销上一步操作"
          @click="emit('undo')"
        >
          <Undo2 class="h-4 w-4" />
        </Button>
        <Button
          size="icon"
          variant="ghost"
          class="h-8 w-8 rounded-lg text-zinc-400 hover:bg-zinc-100 hover:text-zinc-900 disabled:opacity-30 disabled:hover:bg-transparent"
          :disabled="applyingHistory || !canRedo"
          aria-label="恢复上一步操作"
          @click="emit('redo')"
        >
          <Redo2 class="h-4 w-4" />
        </Button>
      </div>

      <div v-if="!isMobile" class="h-6 w-[1px] bg-zinc-200 mx-0.5 md:mx-1"></div>

      <!-- Flow Points 账户余额展示 -->
      <button
        v-if="flowPointBalance !== null && !isMobile"
        type="button"
        class="flex shrink-0 items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium text-zinc-600 transition-colors hover:bg-zinc-100 hover:text-zinc-900 active:scale-95 tabular-nums"
        :title="`Flow Points 余额 ${flowPointBalance} 点，点击查看明细与兑换`"
        :aria-label="`Flow Points 余额 ${flowPointBalance} 点，前往兑换`"
        @click="emit('goToAiRecords')"
      >
        <FlowPointIcon class="h-4 w-4 text-zinc-700" />
        <span>{{ Number(flowPointBalance).toLocaleString("zh-CN", { maximumFractionDigits: 1 }) }} 点</span>
      </button>

      <div v-if="flowPointBalance !== null && !isMobile" class="h-6 w-[1px] bg-zinc-200 mx-0.5 md:mx-1"></div>

      <!-- Desktop Action Buttons -->
      <div v-if="!isMobile" class="flex items-center gap-2">
        <Button size="sm" variant="outline" class="flex h-9 shrink-0 items-center justify-center border-zinc-200 px-3 text-[13px] font-medium text-zinc-600 hover:bg-wb-hover hover:text-zinc-900" @click="emit('openTemplate')">
          <LayoutTemplate class="h-4 w-4 shrink-0" /> <span>模板</span>
        </Button>
        <Button size="sm" variant="outline" class="flex h-9 shrink-0 items-center justify-center border-zinc-200 px-3 text-[13px] font-medium text-zinc-600 hover:bg-wb-hover hover:text-zinc-900" @click="emit('openStyle')">
          <Settings class="h-4 w-4 shrink-0" /> <span>样式</span>
        </Button>
        <Button size="sm" variant="outline" class="flex h-9 shrink-0 items-center justify-center border-zinc-200 px-3 text-[13px] font-medium text-zinc-600 hover:bg-wb-hover hover:text-zinc-900" title="版本历史" aria-label="版本历史" @click="emit('openVersions')">
          <History class="h-4 w-4 shrink-0" /> <span class="hidden xl:inline">版本</span>
        </Button>
        <Button size="sm" variant="outline" class="flex h-9 shrink-0 items-center justify-center border-zinc-200 px-3 text-[13px] font-medium text-zinc-600 hover:bg-wb-hover hover:text-zinc-900" @click="emit('openShare')">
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
        class="p-2 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-zinc-100 focus:outline-none transition-colors"
        :aria-expanded="mobileMenuOpen"
        aria-label="更多操作"
        @click="mobileMenuOpen = !mobileMenuOpen"
      >
        <Menu v-if="!mobileMenuOpen" class="h-5 w-5" />
        <X v-else class="h-5 w-5" />
      </button>
    </div>

    <!-- Mobile Dropdown Menu -->
    <Transition name="modal-fade">
      <div v-if="isMobile && mobileMenuOpen" ref="mobileMenuRef" class="absolute top-[calc(100%_-_4px)] right-2 z-popover w-40 space-y-0.5 rounded-xl border border-zinc-200 bg-white p-1.5 shadow-wb-popup">
        <div
          v-if="flowPointBalance !== null"
          class="flex items-center justify-between px-2.5 py-2 rounded-lg bg-zinc-100/70 text-zinc-700 text-xs font-medium mb-1 cursor-pointer hover:bg-zinc-200/50 transition-colors"
          @click="runMobileAction(() => emit('goToAiRecords'))"
        >
          <div class="flex items-center gap-1.5">
            <FlowPointIcon class="h-3.5 w-3.5 text-zinc-600" />
            <span>余额</span>
          </div>
          <span class="font-semibold text-zinc-900">{{ flowPointBalance }}</span>
        </div>
        <button
          type="button"
          class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-zinc-700 hover:bg-zinc-100 transition-colors text-xs font-medium"
          @click="runMobileAction(() => emit('openTemplate'))"
        >
          <LayoutTemplate class="h-3.5 w-3.5 text-zinc-500" />
          <span>模板</span>
        </button>
        <button
          type="button"
          class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-zinc-700 hover:bg-zinc-100 transition-colors text-xs font-medium"
          @click="runMobileAction(() => emit('openStyle'))"
        >
          <Settings class="h-4 w-4 text-zinc-500" />
          <span>样式</span>
        </button>
        <button
          type="button"
          class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-zinc-700 hover:bg-zinc-100 transition-colors text-xs font-medium"
          @click="runMobileAction(() => emit('openVersions'))"
        >
          <History class="h-4 w-4 text-zinc-500" />
          <span>版本历史</span>
        </button>
        <button
          type="button"
          class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-zinc-700 hover:bg-zinc-100 transition-colors text-xs font-medium"
          @click="runMobileAction(() => emit('openShare'))"
        >
          <Share2 class="h-4 w-4 text-zinc-500" />
          <span>分享</span>
        </button>
        <button
          type="button"
          class="flex items-center w-full gap-2 px-2.5 py-2 rounded-lg text-red-600 hover:bg-red-50 transition-colors text-xs font-medium"
          @click="runMobileAction(() => emit('deleteResume'))"
        >
          <Trash2 class="h-4 w-4 text-red-500" />
          <span>删除当前简历</span>
        </button>
        <button
          type="button"
          class="flex items-center justify-center w-full gap-2 px-4 py-2.5 rounded-lg bg-wb-primary text-white hover:bg-wb-primary-hover transition active:scale-95 text-xs font-medium mt-2"
          :disabled="!!exportLoading"
          @click="runMobileAction(() => emit('export', 'pdf'))"
        >
          <Download class="h-4 w-4 text-zinc-400" />
          <span>导出 PDF</span>
        </button>
        <button
          type="button"
          class="flex items-center justify-center w-full gap-2 px-4 py-2.5 rounded-lg border border-zinc-200 text-zinc-700 hover:bg-wb-hover transition active:scale-95 text-xs font-medium"
          :disabled="!!exportLoading"
          @click="runMobileAction(() => emit('export', 'json'))"
        >
          <FileJson class="h-4 w-4 text-zinc-400" />
          <span>导出 JSON</span>
        </button>
      </div>
    </Transition>
  </header>
</template>
