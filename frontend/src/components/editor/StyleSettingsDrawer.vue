<script setup lang="ts">
import { onBeforeUnmount, onMounted, watch } from "vue"
import { Settings, X } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import FieldTip from "@/components/ui/tooltip/FieldTip.vue"
import StyleConfigPanel from "@/components/editor/StyleConfigPanel.vue"
import { createDialogHandle } from "@/components/ui/dialog/dialogState"
import { normalizeResumeLanguage } from "@/utils/resumeLocale"
import type { TemplateConfig } from "@/types/resume"

const props = defineProps<{
  open: boolean
  language: string
  config: TemplateConfig
}>()

const emit = defineEmits<{
  close: []
  "set-language": [language: "zh-CN" | "en"]
  change: []
  "reset-default": []
  "fit-one-page": []
}>()

const drawerDialog = createDialogHandle()

watch(
  () => props.open,
  (open) => {
    if (open) drawerDialog.open()
    else drawerDialog.close()
  },
  { immediate: true },
)

function onKeydown(event: KeyboardEvent) {
  if (event.key === "Escape" && props.open && drawerDialog.isTop()) {
    event.preventDefault()
    emit("close")
  }
}

onMounted(() => window.addEventListener("keydown", onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener("keydown", onKeydown)
  drawerDialog.dispose()
})
</script>

<template>
  <Transition name="slide-panel">
    <aside
      v-if="open"
      role="dialog"
      aria-modal="true"
      aria-label="样式设置"
      class="wb-anim-drawer-right absolute bottom-0 right-0 top-0 z-drawer flex w-full flex-col border-l border-zinc-200/80 bg-white/95 backdrop-blur-2xl shadow-wb-drawer md:w-[420px]"
    >
      <div class="shrink-0 border-b border-zinc-100/80 bg-white/50 px-4 py-2.5 md:px-5 md:py-3.5">
        <div class="flex items-center justify-between gap-3">
          <h2 class="flex items-center gap-2 text-base font-semibold tracking-tight text-zinc-900 md:text-lg">
            <Settings class="h-4 w-4 text-zinc-700 md:h-5 md:w-5" /> 样式设置
          </h2>
          <Button
            size="icon"
            variant="ghost"
            aria-label="关闭样式设置"
            class="inline-flex h-8 w-8 rounded-full text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
            @click="emit('close')"
          >
            <X class="h-4 w-4" />
          </Button>
        </div>
      </div>
      <div class="thin-scrollbar min-h-0 flex-1 overflow-y-auto bg-white/40 p-6">
        <section class="mb-8">
          <div class="mb-3 flex items-center gap-1.5">
            <h3 class="text-[14px] font-semibold text-zinc-900">简历语言</h3>
            <FieldTip text="切换语言会更新默认模块标题、字段标签和导出语言；已填写正文、手动修改或 AI 生成的标题不会被覆盖。" />
          </div>
          <div class="grid grid-cols-2 gap-1 rounded-md bg-zinc-100 p-0.5">
            <button
              class="h-8 rounded text-[13px] font-medium transition-colors"
              :class="normalizeResumeLanguage(language) === 'zh-CN' ? 'bg-white text-zinc-900 ring-1 ring-zinc-200/70' : 'text-zinc-500 hover:text-zinc-900'"
              @click="emit('set-language', 'zh-CN')"
            >
              简体中文
            </button>
            <button
              class="h-8 rounded text-[13px] font-medium transition-colors"
              :class="normalizeResumeLanguage(language) === 'en' ? 'bg-white text-zinc-900 ring-1 ring-zinc-200/70' : 'text-zinc-500 hover:text-zinc-900'"
              @click="emit('set-language', 'en')"
            >
              English
            </button>
          </div>
        </section>
        <StyleConfigPanel :config="config" @change="emit('change')" @reset-default="emit('reset-default')" @fit-one-page="emit('fit-one-page')" />
      </div>
    </aside>
  </Transition>
</template>
