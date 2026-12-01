<script setup lang="ts">
import { computed } from "vue"
import { Copy, Trash2 } from "lucide-vue-next"
import { formatRelativeTime } from "@/utils/time"
import { toPlainLines } from "@/utils/text"
import { TEMPLATE_DEFAULTS } from "@/stores/resume"
import type { TemplateItem } from "@/api/template"
import type { ResumeItem } from "@/types/resume"

const props = defineProps<{
  item: ResumeItem
  templates: TemplateItem[]
  templateNames: Record<string, string>
  isTitleTruncated?: boolean
}>()

defineEmits<{
  edit: [id: number]
  duplicate: [id: number]
  delete: [id: number]
  checkTitle: [event: MouseEvent, id: number]
}>()

const template = computed(() => props.templates.find((item) => item.template_id === props.item.template_id))
const templateName = computed(() => props.templateNames[props.item.template_id] || template.value?.name || "自定义模板")
const updatedLabel = computed(() => formatRelativeTime(props.item.update_time || props.item.create_time, { empty: "最近" }))
const languageLabel = computed(() => (props.item.language === "en" ? "English" : "简体中文"))

const DARK_HERO_TEMPLATES = new Set(["blue_timeline", "modern", "executive_panel"])

const themeColor = computed(() => {
  const configured = String(props.item.template_config?.theme_color || "").trim()
  return configured || TEMPLATE_DEFAULTS[props.item.template_id]?.theme_color || "#2563eb"
})
const hasDarkHero = computed(() => DARK_HERO_TEMPLATES.has(props.item.template_id))

const basics = computed<Record<string, any>>(() => {
  const raw = props.item.resume_data?.basics
  return raw && typeof raw === "object" ? raw : {}
})

const displayName = computed(() => {
  const name = String(basics.value.name || "").trim()
  return name || props.item.title || "未命名简历"
})

const displayPosition = computed(() => String(basics.value.title || "").trim())

const metaChips = computed(() => {
  const b = basics.value
  return [b.location, b.highest_degree, b.status, b.email, b.phone]
    .map((v) => String(v || "").trim())
    .filter(Boolean)
    .slice(0, 3)
})

interface PreviewBlock {
  title: string
  lines: string[]
  tags?: string[]
}

const DEFAULT_SECTION_TITLES: Record<string, string> = {
  summary: "个人简介",
  education: "教育经历",
  work: "工作经历",
  projects: "项目经历",
  skills: "专业技能",
  awards: "荣誉奖项",
}

const previewBlocks = computed<PreviewBlock[]>(() => {
  const data = props.item.resume_data as Record<string, any> | undefined
  if (!data || typeof data !== "object") return []
  const layout = (data.layout && typeof data.layout === "object" ? data.layout : {}) as Record<string, any>
  const hidden = new Set<string>(Array.isArray(layout.hidden_sections) ? layout.hidden_sections : [])
  const order: string[] = Array.isArray(layout.section_order) && layout.section_order.length
    ? layout.section_order
    : ["basics", "summary", "education", "work", "projects", "skills", "awards"]
  const titles = (layout.section_titles && typeof layout.section_titles === "object" ? layout.section_titles : {}) as Record<string, string>
  const customMap = new Map<string, any>(
    (Array.isArray(data.custom_sections) ? data.custom_sections : [])
      .filter((s: any) => s && typeof s === "object" && s.id)
      .map((s: any) => [String(s.id), s]),
  )

  const blocks: PreviewBlock[] = []
  for (const key of order) {
    if (key === "basics" || hidden.has(key)) continue
    if (blocks.length >= 3) break

    if (key === "summary") {
      const lines = toPlainLines(data.summary?.content || "")
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter(Boolean)
        .slice(0, 2)
      if (lines.length) blocks.push({ title: titles[key] || DEFAULT_SECTION_TITLES[key], lines })
    } else if (key === "education" && Array.isArray(data.education)) {
      const lines = data.education
        .map((e: any) => [e?.school, e?.major, e?.degree].filter(Boolean).join(" · "))
        .filter(Boolean)
        .slice(0, 2)
      if (lines.length) blocks.push({ title: titles[key] || DEFAULT_SECTION_TITLES[key], lines })
    } else if (key === "work" && Array.isArray(data.work)) {
      const lines = data.work
        .map((w: any) => [w?.company, w?.position].filter(Boolean).join(" · "))
        .filter(Boolean)
        .slice(0, 2)
      if (lines.length) blocks.push({ title: titles[key] || DEFAULT_SECTION_TITLES[key], lines })
    } else if (key === "projects" && Array.isArray(data.projects)) {
      const lines = data.projects
        .map((p: any) => [p?.name, p?.role].filter(Boolean).join(" · "))
        .filter(Boolean)
        .slice(0, 2)
      if (lines.length) blocks.push({ title: titles[key] || DEFAULT_SECTION_TITLES[key], lines })
    } else if (key === "skills" && Array.isArray(data.skills)) {
      const tags: string[] = []
      const lines: string[] = []
      for (const s of data.skills) {
        if (Array.isArray(s?.keywords)) {
          for (const kw of s.keywords) {
            const text = String(kw || "").trim()
            if (text && !tags.includes(text) && tags.length < 6) tags.push(text)
          }
        }
        if (!tags.length && s?.description) {
          const plain = toPlainLines(s.description).split(/\r?\n/).map((line) => line.trim()).find(Boolean)
          if (plain && lines.length < 2) lines.push(plain)
        }
      }
      if (tags.length || lines.length) {
        blocks.push({ title: titles[key] || DEFAULT_SECTION_TITLES[key], lines, tags })
      }
    } else if (key === "awards" && Array.isArray(data.awards)) {
      const lines = data.awards.map((a: any) => String(a?.name || "").trim()).filter(Boolean).slice(0, 2)
      if (lines.length) blocks.push({ title: titles[key] || DEFAULT_SECTION_TITLES[key], lines })
    } else if (customMap.has(key)) {
      const sec = customMap.get(key)
      const lines = (Array.isArray(sec?.items) ? sec.items : [])
        .map((it: any) => String(it?.name || it?.title || it?.company || it?.organization || "").trim())
        .filter(Boolean)
        .slice(0, 2)
      if (lines.length) blocks.push({ title: titles[key] || sec?.title || "自定义模块", lines })
    }
  }
  return blocks
})
</script>

<template>
  <div
    class="group relative flex cursor-pointer flex-col overflow-hidden rounded-xl bg-white ring-1 ring-zinc-200/70 transition duration-100 hover:ring-zinc-300"
    @click="$emit('edit', item.id)"
  >
    <div class="touch-always-visible absolute right-3 top-3 z-base flex translate-y-0.5 items-center gap-1.5 opacity-0 transition duration-100 group-hover:translate-y-0 group-hover:opacity-100">
      <button class="rounded-md border border-zinc-200/70 bg-white/95 p-1 text-zinc-500 backdrop-blur transition-colors hover:text-zinc-900 active:scale-95 sm:p-1.5" aria-label="复制简历" @click.stop="$emit('duplicate', item.id)">
        <Copy class="h-3.5 w-3.5" />
      </button>
      <button class="rounded-md border border-zinc-200/70 bg-white/95 p-1 text-zinc-500 backdrop-blur transition-colors hover:border-red-100 hover:bg-red-50 hover:text-red-600 active:scale-95 sm:p-1.5" aria-label="删除简历" @click.stop="$emit('delete', item.id)">
        <Trash2 class="h-3.5 w-3.5" />
      </button>
    </div>

    <!-- 真实简历内容微缩卡：按当前简历的主题色、真实姓名与前 3 个有效模块生成，告别千篇一律的示例假脸 -->
    <div class="pointer-events-none relative aspect-[1/1.1] w-full overflow-hidden bg-zinc-100/70 p-2.5 sm:p-3">
      <div class="flex h-full w-full flex-col overflow-hidden rounded-md border border-zinc-200/70 bg-[#ffffff] text-[#111827] shadow-xs transition-transform duration-150 ease-out group-hover:scale-[1.02]">
        <div
          class="shrink-0 px-3 py-2.5"
          :style="hasDarkHero ? { backgroundColor: themeColor, color: '#ffffff' } : { borderTop: `3px solid ${themeColor}` }"
        >
          <div class="truncate text-[13px] font-bold leading-snug tracking-tight" :style="hasDarkHero ? { color: '#ffffff' } : { color: '#111827' }">
            {{ displayName }}
          </div>
          <div
            v-if="displayPosition"
            class="mt-0.5 truncate text-[10.5px] font-medium leading-tight"
            :style="hasDarkHero ? { color: 'rgba(255,255,255,0.88)' } : { color: themeColor }"
          >
            {{ displayPosition }}
          </div>
          <div v-if="metaChips.length" class="mt-1.5 flex flex-wrap gap-x-2 gap-y-0.5 text-[9.5px] leading-tight" :style="hasDarkHero ? { color: 'rgba(255,255,255,0.82)' } : { color: '#6b7280' }">
            <span v-for="chip in metaChips" :key="chip" class="max-w-full truncate">{{ chip }}</span>
          </div>
        </div>

        <div class="flex-1 space-y-2 overflow-hidden px-3 py-2">
          <template v-if="previewBlocks.length">
            <div v-for="block in previewBlocks" :key="block.title" class="space-y-1">
              <div class="flex items-center gap-1.5 border-b border-[#e5e7eb] pb-0.5">
                <span class="h-2.5 w-0.5 shrink-0 rounded-full" :style="{ backgroundColor: themeColor }"></span>
                <span class="truncate text-[10px] font-semibold tracking-wide text-[#111827]">{{ block.title }}</span>
              </div>
              <div v-if="block.tags?.length" class="flex flex-wrap gap-1 pt-0.5">
                <span
                  v-for="tag in block.tags"
                  :key="tag"
                  class="max-w-[92px] truncate rounded bg-[#f4f4f5] px-1.5 py-0.5 text-[9px] font-medium text-[#3f3f46]"
                >
                  {{ tag }}
                </span>
              </div>
              <p
                v-for="(line, idx) in block.lines"
                :key="idx"
                class="line-clamp-1 text-[10px] leading-relaxed text-[#4b5563]"
              >
                {{ line }}
              </p>
            </div>
          </template>
          <div v-else class="space-y-2 pt-1">
            <div class="h-2 w-2/5 rounded bg-[#e5e7eb]"></div>
            <div class="h-1.5 w-full rounded bg-[#f3f4f6]"></div>
            <div class="h-1.5 w-5/6 rounded bg-[#f3f4f6]"></div>
            <div class="mt-3 h-2 w-1/3 rounded bg-[#e5e7eb]"></div>
            <div class="h-1.5 w-11/12 rounded bg-[#f3f4f6]"></div>
          </div>
        </div>
      </div>
      <div class="pointer-events-none absolute inset-x-0 bottom-0 h-14 bg-gradient-to-t from-white via-white/85 to-transparent"></div>
    </div>

    <div class="flex flex-1 flex-col px-3 pb-3 pt-2.5 sm:px-3.5 sm:pb-3.5">
      <div class="group/title relative mb-1.5">
        <h2 class="truncate text-xs font-medium tracking-tight text-zinc-900 transition-colors group-hover/title:text-zinc-950 sm:text-sm" @mouseenter="$emit('checkTitle', $event, item.id)">{{ item.title }}</h2>
        <div v-if="isTitleTruncated" class="pointer-events-none absolute bottom-full left-0 z-popover mb-1.5 hidden w-max max-w-[280px] whitespace-normal break-words rounded-xl bg-[#404040] px-3.5 py-2.5 text-[13px] font-medium leading-[18px] text-[#fff] group-hover/title:block">
          {{ item.title }}
          <div class="pointer-events-none absolute left-4 top-full -mt-1 h-2 w-2 rotate-45 bg-[#404040]"></div>
        </div>
      </div>
      <div class="mt-1.5 flex min-h-[24px] items-center justify-between text-xs tracking-wide text-zinc-400/90">
        <span class="truncate pr-1 sm:pr-2" :title="`${updatedLabel} · ${languageLabel}`">{{ updatedLabel }}<span class="hidden sm:inline"> · {{ languageLabel }}</span></span>
        <div class="relative flex shrink-0 items-center">
          <span class="inline-flex shrink-0 items-center rounded bg-zinc-100 px-1.5 py-0.5 text-xs font-medium tracking-wide text-zinc-500 transition-opacity duration-100 group-hover:pointer-events-none group-hover:opacity-0 sm:px-2 sm:py-1">
            {{ templateName }}
          </span>
          <span class="absolute right-0 hidden translate-x-1 shrink-0 items-center gap-1 whitespace-nowrap text-xs font-medium text-zinc-700 opacity-0 transition duration-100 group-hover:translate-x-0 group-hover:text-zinc-900 group-hover:opacity-100 sm:flex">
            点击编辑 &rarr;
          </span>
        </div>
      </div>
    </div>
  </div>
</template>
