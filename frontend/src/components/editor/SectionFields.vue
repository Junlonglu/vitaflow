<script setup lang="ts">
import { computed, ref, watch } from "vue"
import Label from "@/components/ui/label/Label.vue"
import Input from "@/components/ui/input/Input.vue"
import RichTextEditor from "./RichTextEditor.vue"
import RichTextListEditor from "./RichTextListEditor.vue"
import EditableFieldLabel from "./EditableFieldLabel.vue"

const props = defineProps<{
  item: any
  sectionKey: string
  displayFieldLabels?: Record<string, string>
  editableDisplayFields?: string[]
  customizedDisplayFields?: string[]
}>()
const emit = defineEmits<{
  change: []
  updateFieldLabel: [fieldKey: string, value: string]
  resetFieldLabel: [fieldKey: string]
}>()

const fieldLabels: Record<string, string> = {
  school: "学校", major: "专业", degree: "学历", start_date: "开始时间", end_date: "结束时间",
  name: "名称", keywords: "关键词", company: "公司", position: "职位", role: "角色",
  tech_stack: "技术栈", date: "时间",
}

const fieldOrder: Record<string, number> = {
  school: 1,
  company: 2,
  name: 3,
  major: 4,
  position: 5,
  role: 6,
  degree: 7,
  date: 8,
  start_date: 9,
  end_date: 10,
  tech_stack: 11,
  keywords: 12,
}

const sortedKeys = computed(() => {
  return Object.keys(props.item)
    .filter(k => !['id', 'description', 'highlights'].includes(k))
    .sort((a, b) => (fieldOrder[a] ?? 99) - (fieldOrder[b] ?? 99))
})

const sectionHints: Record<string, { description: string; highlights: string }> = {
  education: { description: "例如：主修课程、GPA、竞赛经历等", highlights: "每行一条学习成果" },
  skills: { description: "例如：熟悉 Spring Boot、MySQL、Redis，有接口设计和性能优化经验", highlights: "每行一条技能亮点" },
  work: { description: "例如：负责的业务、技术栈、协作方式和结果", highlights: "每行一条工作成果" },
  projects: { description: "例如：项目背景、职责范围、核心技术和上线结果", highlights: "每行一条项目亮点" },
  awards: { description: "例如：奖项级别、获奖背景或作品说明", highlights: "每行一条说明" },
}

function splitInputTags(value: unknown) {
  if (Array.isArray(value)) return value.map((item) => String(item).trim()).filter(Boolean)
  const parts = String(value ?? "").split(/[,，、;；\n\r]+/).map((item) => item.trim()).filter(Boolean)
  return Array.from(new Set(parts))
}

// 关键词输入框保留独立文本草稿：逐键分词再 join 会立刻吃掉刚敲的逗号，导致无法分隔多个技能。
const keywordDraft = ref(Array.isArray(props.item?.keywords) ? props.item.keywords.join(", ") : String(props.item?.keywords ?? ""))
const editingKeywords = ref(false)

watch(
  () => props.item?.keywords,
  (val) => {
    if (editingKeywords.value) return
    keywordDraft.value = Array.isArray(val) ? val.join(", ") : String(val ?? "")
  },
  { deep: true },
)

function getFieldValue(item: any, key: string) {
  if (key === "keywords") return keywordDraft.value
  return item[key]
}

function setFieldValue(item: any, key: string, value: unknown) {
  if (key === "keywords") {
    editingKeywords.value = true
    keywordDraft.value = String(value ?? "")
    item[key] = splitInputTags(keywordDraft.value)
    emit("change")
    return
  }
  item[key] = value
  emit("change")
}

function commitKeywords(item: any) {
  editingKeywords.value = false
  const prev = Array.isArray(item.keywords) ? item.keywords.map((v: unknown) => String(v)) : []
  const parsed = splitInputTags(keywordDraft.value)
  const changed = parsed.length !== prev.length || parsed.some((tag, idx) => tag !== prev[idx])
  item.keywords = parsed
  keywordDraft.value = parsed.join(", ")
  if (changed) emit("change")
}

function handleFieldEnter(event: KeyboardEvent, item: any, key: string) {
  if (key !== "keywords" || event.isComposing) return
  event.preventDefault()
  commitKeywords(item)
}

function displayFieldLabel(key: string) {
  return props.displayFieldLabels?.[key] ?? fieldLabels[key] ?? key
}
</script>
<template>
  <div class="px-5 py-5 sm:px-6 sm:py-6">
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <div v-for="key in sortedKeys" :key="key" :class="{ 'sm:col-span-2': ['tech_stack', 'keywords'].includes(key) }">
        <div class="flex items-center justify-between mb-1.5">
          <div class="flex items-center">
            <EditableFieldLabel
              v-if="editableDisplayFields?.includes(key)"
              :model-value="displayFieldLabel(key)"
              :fallback-label="fieldLabels[key] || key"
              :customized="customizedDisplayFields?.includes(key)"
              @update:model-value="emit('updateFieldLabel', key, $event)"
              @reset="emit('resetFieldLabel', key)"
              class="!mb-0"
            />
            <Label v-else class="text-[13px] text-zinc-600 block font-medium m-0">{{ displayFieldLabel(key) }}</Label>
          </div>
          <slot :name="`append-${key}`"></slot>
        </div>
        <Input 
          :model-value="getFieldValue(item, key)" 
          :placeholder="key === 'keywords' ? '多个关键词用逗号或顿号分隔，如 Python, FastAPI, Redis' : displayFieldLabel(key)"
          @update:model-value="setFieldValue(item, key, $event)"
          @blur="key === 'keywords' && commitKeywords(item)"
          @keydown.enter="handleFieldEnter($event, item, key)"
        />
        <div v-if="key === 'keywords' && Array.isArray(item.keywords) && item.keywords.length" class="mt-2 flex flex-wrap gap-1.5">
          <span
            v-for="tag in item.keywords"
            :key="tag"
            class="inline-flex items-center rounded-md bg-zinc-100 px-2 py-0.5 text-xs text-zinc-600"
          >
            {{ tag }}
          </span>
        </div>
      </div>
    </div>
    <div class="mt-4">
      <div class="flex items-center justify-between mb-1.5">
        <Label class="text-[13px] text-zinc-600 block font-medium m-0">详细说明</Label>
        <slot name="append-description"></slot>
      </div>
      <RichTextEditor v-model="item.description" :placeholder="sectionHints[sectionKey]?.description || '填写详细说明'" @update:model-value="$emit('change')" />
    </div>
    <div v-if="'highlights' in item" class="mt-4">
      <Label class="text-[13px] text-zinc-600 mb-1.5 block font-medium">亮点</Label>
      <RichTextListEditor :model-value="item.highlights || []" :placeholder="sectionHints[sectionKey]?.highlights || '输入亮点，可使用列表、加粗等格式'" @update:model-value="item.highlights = $event; $emit('change')" />
    </div>
  </div>
</template>
