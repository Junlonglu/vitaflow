<script setup lang="ts">
import { onBeforeUnmount, onMounted, watch } from "vue"
import { ArrowRight, CheckCircle2, LayoutTemplate, X } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import TemplatePreview from "@/components/templates/TemplatePreview.vue"
import { createDialogHandle } from "@/components/ui/dialog/dialogState"
import type { TemplateItem } from "@/api/template"

const props = defineProps<{
  open: boolean
  templates: TemplateItem[]
  currentTemplateId?: string
  loading?: boolean
  error?: string
}>()

const emit = defineEmits<{
  close: []
  select: [templateId: string]
  retry: []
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
      aria-label="选择模板"
      class="wb-anim-drawer-right absolute bottom-0 right-0 top-0 z-drawer flex w-full flex-col border-l border-zinc-200/80 bg-white/95 backdrop-blur-2xl shadow-wb-drawer md:w-[420px]"
    >
      <div class="shrink-0 border-b border-zinc-100/80 bg-white/50 px-4 py-2.5 md:px-5 md:py-3.5">
        <div class="flex items-center justify-between gap-3">
          <h2 class="flex items-center gap-2 text-base font-semibold tracking-tight text-zinc-900 md:text-lg">
            <LayoutTemplate class="h-4 w-4 text-zinc-700 md:h-5 md:w-5" /> 选择模板
          </h2>
          <Button
            size="icon"
            variant="ghost"
            aria-label="关闭模板选择"
            class="inline-flex h-8 w-8 rounded-full text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
            @click="emit('close')"
          >
            <X class="h-4 w-4" />
          </Button>
        </div>
      </div>
      <div class="thin-scrollbar min-h-0 flex-1 overflow-y-auto bg-white/40 p-4 sm:p-5">
        <div v-if="loading" class="grid grid-cols-2 gap-3.5">
          <div v-for="i in 6" :key="i" class="rounded-xl border border-zinc-200/70 bg-white p-3">
            <div class="aspect-[4/3] w-full animate-pulse rounded-lg bg-zinc-100"></div>
            <div class="mt-3 h-3.5 w-20 animate-pulse rounded bg-zinc-100"></div>
          </div>
        </div>
        <div v-else-if="error" class="rounded-xl border border-red-200 bg-red-50 p-5 text-center text-sm text-red-700">
          <p>{{ error }}</p>
          <Button size="sm" variant="outline" class="mt-3" @click="emit('retry')">重新加载</Button>
        </div>
        <div v-else class="grid grid-cols-2 gap-3.5">
          <article
            v-for="item in templates"
            :key="item.template_id"
            class="group flex cursor-pointer flex-col rounded-xl border border-zinc-200/70 bg-white p-2.5 transition-colors hover:border-zinc-300 sm:p-3"
            @click="emit('select', item.template_id)"
          >
            <div class="relative aspect-[4/3] w-full overflow-hidden rounded-lg border border-zinc-100 bg-white">
              <div class="absolute inset-x-0 top-0">
                <TemplatePreview :html="item.preview_html" />
              </div>
              <div class="pointer-events-none absolute inset-x-0 bottom-0 h-12 bg-gradient-to-t from-white to-transparent"></div>
            </div>
            <div class="mt-2.5 flex flex-1 flex-col gap-0.5 sm:mt-3 sm:gap-1">
              <h3 class="truncate text-xs font-medium text-zinc-900 sm:text-sm">{{ item.name }}</h3>
              <p class="text-xs text-zinc-500">{{ item.category }}适用</p>
            </div>
            <div
              class="mt-2.5 flex items-center justify-between border-t border-zinc-100 pt-2 text-xs font-semibold sm:mt-3 sm:pt-2.5"
              :class="currentTemplateId === item.template_id ? 'text-zinc-400' : 'text-zinc-900'"
            >
              <span>{{ currentTemplateId === item.template_id ? "当前使用" : "立即应用" }}</span>
              <CheckCircle2 v-if="currentTemplateId === item.template_id" class="h-3 w-3 shrink-0 text-zinc-400 sm:h-3.5 sm:w-3.5" />
              <ArrowRight v-else class="h-3 w-3 shrink-0 transition-transform group-hover:translate-x-1 sm:h-3.5 sm:w-3.5" />
            </div>
          </article>
        </div>
      </div>
    </aside>
  </Transition>
</template>
