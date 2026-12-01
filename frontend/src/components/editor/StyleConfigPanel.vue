<script setup lang="ts">
import { ref, watch } from "vue"
import { RotateCcw, Plus, Minus, Check, Minimize2 } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import Label from "@/components/ui/label/Label.vue"
import Switch from "@/components/ui/switch/Switch.vue"
import { normalizeTemplateConfig } from "@/stores/resume"
import type { TemplateConfig } from "@/types/resume"

const props = defineProps<{ config: TemplateConfig }>()
const emit = defineEmits<{ change: []; resetDefault: []; fitOnePage: [] }>()

interface NumberFieldSpec {
  key: string
  label: string
  unit: string
  min: number
  max: number
  step: number
}

// 边界与后端 backend/app/core/template_config.py 严格对齐，避免输入超界后被静默丢弃。
const numberFields: NumberFieldSpec[] = [
  { key: "name_font_size", label: "姓名字号", unit: "px", min: 12, max: 72, step: 1 },
  { key: "title_font_size", label: "标题字号", unit: "px", min: 8, max: 40, step: 1 },
  { key: "body_font_size", label: "正文字号", unit: "px", min: 8, max: 24, step: 1 },
  { key: "line_height", label: "正文行高", unit: "倍", min: 1.0, max: 2.5, step: 0.1 },
  { key: "page_margin_top", label: "首页上边距", unit: "mm", min: 0, max: 40, step: 1 },
  { key: "page_margin_right", label: "右边距", unit: "mm", min: 0, max: 40, step: 1 },
  { key: "page_margin_bottom", label: "首页下边距", unit: "mm", min: 0, max: 40, step: 1 },
  { key: "page_margin_left", label: "左边距", unit: "mm", min: 0, max: 40, step: 1 },
  { key: "next_page_margin_top", label: "续页上边距", unit: "mm", min: 0, max: 40, step: 1 },
  { key: "next_page_margin_bottom", label: "续页下边距", unit: "mm", min: 0, max: 40, step: 1 },
  { key: "section_margin_top", label: "模块上间距", unit: "px", min: 0, max: 40, step: 1 },
  { key: "section_margin_bottom", label: "模块下间距", unit: "px", min: 0, max: 40, step: 1 },
  { key: "section_title_margin_bottom", label: "模块标题间距", unit: "px", min: 0, max: 40, step: 1 },
]

// 字体预览使用与后端 FONT_PRESETS 一致的真实字体回退栈，确保 4 张字体卡肉眼可辨。
const fonts = [
  { value: "vf-sans", label: "简洁黑体", stack: '"Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif' },
  { value: "vf-serif", label: "正式宋体", stack: '"Noto Serif SC", "Songti SC", "SimSun", Georgia, serif' },
  { value: "vf-rounded", label: "温和圆体", stack: '"Yuanti SC", "HarmonyOS Sans SC", "Arial Rounded MT Bold", "PingFang SC", sans-serif' },
  { value: "vf-kai", label: "文雅楷体", stack: '"LXGW WenKai", "STKaiti", "KaiTi", "Kaiti SC", serif' },
]

const avatarPositions = [
  { value: "left", label: "靠左" },
  { value: "center", label: "居中" },
  { value: "right", label: "靠右" },
] as const

const colorFields = [
  { key: "theme_color", label: "主题色" },
  { key: "bg_color", label: "背景颜色" },
  { key: "name_font_color", label: "姓名颜色" },
  { key: "title_font_color", label: "标题颜色" },
  { key: "body_font_color", label: "正文颜色" },
  { key: "icon_color", label: "图标颜色" },
]

const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/
const colorDrafts = ref<Record<string, string>>({})

function syncColorDrafts() {
  const next: Record<string, string> = {}
  for (const field of colorFields) {
    next[field.key] = getColorValue(field.key)
  }
  colorDrafts.value = next
}

watch(() => props.config, syncColorDrafts, { immediate: true, deep: true })

function getConfigValue(field: string) {
  return Number((props.config as unknown as Record<string, number>)[field] ?? 0)
}

function clampFieldValue(spec: NumberFieldSpec, raw: number): number {
  const clamped = Math.min(spec.max, Math.max(spec.min, raw))
  return spec.step < 1 ? Number(clamped.toFixed(1)) : Math.round(clamped)
}

function setConfigValue(spec: NumberFieldSpec, value: string, commitClamp = false, inputEl?: HTMLInputElement) {
  const trimmed = value.trim()
  const parsed = trimmed === "" ? Number.NaN : Number(trimmed)
  if (!Number.isFinite(parsed)) {
    if (commitClamp && inputEl) inputEl.value = String(getConfigValue(spec.key))
    return
  }
  const next = commitClamp ? clampFieldValue(spec, parsed) : parsed
  if (!commitClamp && (parsed < spec.min || parsed > spec.max)) return
  const prev = getConfigValue(spec.key)
  ;(props.config as unknown as Record<string, number>)[spec.key] = next
  if (commitClamp && inputEl) inputEl.value = String(next)
  if (next !== prev) emit("change")
}

function stepConfigValue(spec: NumberFieldSpec, delta: number) {
  const current = getConfigValue(spec.key)
  const next = clampFieldValue(spec, current + delta)
  if (next === current) return
  ;(props.config as unknown as Record<string, number>)[spec.key] = next
  emit("change")
}

function selectAvatarPosition(value: TemplateConfig["avatar_position"]) {
  props.config.avatar_position = value
  emit("change")
}

function getColorValue(field: string): string {
  const raw = String((props.config as unknown as Record<string, string>)[field] || "#000000").trim()
  return HEX_COLOR_RE.test(raw) ? raw.toUpperCase() : "#000000"
}

function applyColor(field: string, value: string) {
  const normalized = value.trim().startsWith("#") ? value.trim() : `#${value.trim()}`
  colorDrafts.value[field] = normalized.toUpperCase()
  if (!HEX_COLOR_RE.test(normalized)) return
  ;(props.config as unknown as Record<string, string>)[field] = normalized.toLowerCase()
  if (field === "icon_color") {
    props.config.header_icon_color = normalized.toLowerCase()
  }
  emit("change")
}

function resetColorDraft(field: string) {
  colorDrafts.value[field] = getColorValue(field)
}

function resetDefaultStyle() {
  const templateId = props.config.template_id || "tech"
  Object.assign(props.config, normalizeTemplateConfig({}, templateId))
  syncColorDrafts()
  emit("resetDefault")
}
</script>
<template>
  <div class="space-y-4 rounded-lg border border-zinc-200 bg-white p-4">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h3 class="text-sm font-semibold">样式设置</h3>
      <div class="flex items-center gap-1.5">
        <Button size="sm" variant="outline" class="h-8 shrink-0 border-amber-200 bg-amber-50/80 text-xs text-amber-800 hover:bg-amber-100" title="收紧行高、页边距与模块间距，快速压回一页" @click="emit('fitOnePage')">
          <Minimize2 class="mr-1 h-3.5 w-3.5" />
          一键适配一页
        </Button>
        <Button size="sm" variant="outline" class="h-8 shrink-0 border-zinc-200 text-xs text-zinc-600 hover:bg-wb-hover hover:text-zinc-900" @click="resetDefaultStyle">
          <RotateCcw class="mr-1 h-3.5 w-3.5" />
          恢复默认
        </Button>
      </div>
    </div>
    <div>
      <Label class="text-xs font-medium text-zinc-700">字体排版</Label>
      <div class="mt-2 grid grid-cols-2 gap-2.5">
        <button
          v-for="item in fonts"
          :key="item.value"
          type="button"
          class="flex flex-col items-start rounded-lg border p-2.5 transition duration-100 active:scale-95 text-left w-full select-none"
          :class="config.font_family === item.value ? 'border-zinc-900 bg-zinc-900 text-white' : 'border-zinc-200/80 bg-zinc-50/50 text-zinc-600 hover:border-zinc-300 hover:bg-white hover:text-zinc-900'"
          @click="config.font_family = item.value; $emit('change')"
        >
          <div class="flex w-full items-center justify-between">
            <span class="text-base font-semibold tracking-wide" :style="{ fontFamily: item.stack }">Aa 文</span>
            <div
              v-if="config.font_family === item.value"
              class="flex h-4 w-4 items-center justify-center rounded-full bg-white text-zinc-900"
            >
              <Check class="h-2.5 w-2.5 stroke-[3]" />
            </div>
          </div>
          <span class="mt-2 text-xs font-medium opacity-90">{{ item.label }}</span>
        </button>
      </div>
    </div>
    <div>
      <Label>头像位置</Label>
      <div class="mt-1.5 grid grid-cols-3 gap-1 rounded-lg bg-zinc-100/80 p-1 w-full">
        <button
          v-for="item in avatarPositions"
          :key="item.value"
          type="button"
          class="flex h-8 items-center justify-center rounded-md text-xs font-medium transition-colors duration-150 whitespace-nowrap select-none"
          :class="config.avatar_position === item.value ? 'bg-white text-zinc-900' : 'text-zinc-500 hover:text-zinc-900'"
          @click="selectAvatarPosition(item.value)"
        >
          {{ item.label }}
        </button>
      </div>
    </div>
    <div class="grid grid-cols-2 gap-3">
      <div v-for="item in colorFields" :key="item.key" class="space-y-1.5">
        <Label class="text-xs font-medium text-zinc-700">{{ item.label }}</Label>
        <div class="flex h-9 w-full items-center gap-2 rounded-lg border border-zinc-200/80 bg-zinc-50/60 px-2.5 transition-colors focus-within:border-zinc-900 focus-within:bg-white">
          <div
            class="relative h-5 w-5 shrink-0 overflow-hidden rounded-full border border-zinc-200/80 transition-transform hover:scale-105 active:scale-95 cursor-pointer"
            :style="{ backgroundColor: getColorValue(item.key) }"
          >
            <input
              :value="getColorValue(item.key)"
              type="color"
              class="absolute inset-[-10px] h-[40px] w-[40px] cursor-pointer opacity-0"
              @input="applyColor(item.key, ($event.target as HTMLInputElement).value)"
            />
          </div>
          <input
            :value="colorDrafts[item.key] ?? getColorValue(item.key)"
            type="text"
            maxlength="7"
            class="w-full bg-transparent text-xs font-mono font-medium text-zinc-700 outline-none uppercase select-all"
            @input="applyColor(item.key, ($event.target as HTMLInputElement).value)"
            @blur="resetColorDraft(item.key)"
          />
        </div>
      </div>
    </div>
    <div class="grid grid-cols-2 gap-3">
      <div v-for="spec in numberFields" :key="spec.key" class="space-y-1.5">
        <div class="flex items-baseline justify-between gap-1">
          <Label class="text-xs font-medium text-zinc-700">{{ spec.label }}</Label>
          <span class="text-xs tabular-nums text-zinc-400">{{ spec.unit }}</span>
        </div>
        <div class="flex h-9 items-center justify-between rounded-lg border border-zinc-200/80 bg-zinc-50/60 p-1 w-full transition-colors focus-within:border-zinc-900 focus-within:bg-white">
          <button
            type="button"
            class="flex h-7 w-7 items-center justify-center rounded-md text-zinc-500 transition hover:bg-white hover:text-zinc-900 active:scale-95 disabled:opacity-40 disabled:hover:bg-transparent"
            :disabled="getConfigValue(spec.key) <= spec.min"
            :aria-label="`减小${spec.label}`"
            @click="stepConfigValue(spec, -spec.step)"
          >
            <Minus class="h-3.5 w-3.5" />
          </button>
          <input
            :value="getConfigValue(spec.key)"
            type="number"
            :min="spec.min"
            :max="spec.max"
            :step="spec.step"
            class="w-12 bg-transparent text-center text-xs font-semibold tabular-nums text-zinc-800 outline-none select-all [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
            @input="setConfigValue(spec, ($event.target as HTMLInputElement).value, false)"
            @blur="setConfigValue(spec, ($event.target as HTMLInputElement).value, true, $event.target as HTMLInputElement)"
          />
          <button
            type="button"
            class="flex h-7 w-7 items-center justify-center rounded-md text-zinc-500 transition hover:bg-white hover:text-zinc-900 active:scale-95 disabled:opacity-40 disabled:hover:bg-transparent"
            :disabled="getConfigValue(spec.key) >= spec.max"
            :aria-label="`增大${spec.label}`"
            @click="stepConfigValue(spec, spec.step)"
          >
            <Plus class="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
    <div class="flex items-center justify-between"><Label>显示头像</Label><Switch v-model="config.show_avatar" @update:model-value="$emit('change')" /></div>
  </div>
</template>
