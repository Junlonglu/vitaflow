<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue"
import { BookOpen, Check, ExternalLink, LoaderCircle, Search } from "lucide-vue-next"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"
import Button from "@/components/ui/button/Button.vue"
import { listInfoFragmentsApi, type InfoFragment } from "@/api/infoFragment"
import { resolveInfoLibraryKind } from "@/lib/infoLibraryMap"
import { errorMessage } from "@/utils/errorText"

const props = defineProps<{
  open: boolean
  sectionKey: string
  sectionTitle: string
  presetType?: string
  applying?: boolean
}>()

const emit = defineEmits<{
  "update:open": [open: boolean]
  apply: [fragmentIds: number[]]
  manage: []
}>()

const loading = ref(false)
const error = ref("")
const keyword = ref("")
const showAllKinds = ref(false)
const items = ref<InfoFragment[]>([])
const selectedIds = ref<number[]>([])

const matchedKind = computed(() => resolveInfoLibraryKind(props.sectionKey, props.presetType))

const activeKindFilter = computed(() => (showAllKinds.value ? "" : matchedKind.value))

let fetchSeq = 0

async function fetchFragments() {
  const seq = ++fetchSeq
  loading.value = true
  error.value = ""
  try {
    const res = await listInfoFragmentsApi({
      kind: activeKindFilter.value || undefined,
      q: keyword.value.trim() || undefined,
      page: 1,
      page_size: 50,
    })
    if (seq !== fetchSeq) return
    items.value = res.items || []
    // 当前分类暂无条目且未搜索时，自动放宽查看全部信息库，避免给用户一片空屏。
    if (!items.value.length && !showAllKinds.value && !keyword.value.trim() && matchedKind.value) {
      showAllKinds.value = true
      const allRes = await listInfoFragmentsApi({ page: 1, page_size: 50 })
      if (seq !== fetchSeq) return
      items.value = allRes.items || []
    }
  } catch (err: unknown) {
    if (seq !== fetchSeq) return
    error.value = errorMessage(err, "加载信息库失败，请稍后重试")
  } finally {
    if (seq === fetchSeq) loading.value = false
  }
}

let searchTimer: ReturnType<typeof setTimeout> | undefined
let resettingKeyword = false

function clearSearchTimer() {
  if (searchTimer) {
    clearTimeout(searchTimer)
    searchTimer = undefined
  }
}

watch(
  () => props.open,
  async (isOpen) => {
    clearSearchTimer()
    if (!isOpen) {
      fetchSeq += 1
      return
    }
    if (keyword.value !== "") {
      resettingKeyword = true
      keyword.value = ""
    }
    selectedIds.value = []
    showAllKinds.value = !matchedKind.value
    void fetchFragments()
    if (resettingKeyword) {
      await nextTick()
      resettingKeyword = false
    }
  },
)

watch(keyword, () => {
  if (!props.open || resettingKeyword) return
  clearSearchTimer()
  searchTimer = setTimeout(() => {
    searchTimer = undefined
    void fetchFragments()
  }, 220)
})

onBeforeUnmount(() => {
  fetchSeq += 1
  clearSearchTimer()
})

function toggleScope(all: boolean) {
  if (showAllKinds.value === all) return
  showAllKinds.value = all
  void fetchFragments()
}

function toggleItem(id: number) {
  if (selectedIds.value.includes(id)) {
    selectedIds.value = selectedIds.value.filter((item) => item !== id)
    return
  }
  if (selectedIds.value.length >= 20) return
  selectedIds.value = [...selectedIds.value, id]
}

function submitApply() {
  if (!selectedIds.value.length || props.applying) return
  emit("apply", [...selectedIds.value])
}
</script>

<template>
  <AppDialog
    :open="open"
    title="从信息库导入"
    :description="`选择要导入到「${sectionTitle}」的信息条目（一次最多选 20 条，相同内容会自动去重）`"
    max-width-class="max-w-2xl"
    body-class="flex min-h-0 flex-1 flex-col overflow-hidden p-0"
    @update:open="emit('update:open', $event)"
  >
    <template #icon>
      <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-zinc-700">
        <BookOpen class="h-4 w-4" />
      </span>
    </template>

    <div class="flex flex-wrap items-center gap-2 border-b border-zinc-100 bg-zinc-50/60 px-5 py-3">
      <div class="relative min-w-[180px] flex-1">
        <Search class="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
        <input
          v-model="keyword"
          type="text"
          placeholder="搜索公司、项目、技能或关键词..."
          class="h-9 w-full rounded-lg border border-zinc-200 bg-white pl-8 pr-3 text-xs text-zinc-800 outline-none transition-colors focus:border-zinc-900"
        />
      </div>
      <div v-if="matchedKind" class="inline-flex rounded-lg bg-zinc-100 p-0.5 text-xs">
        <button
          type="button"
          class="rounded-md px-2.5 py-1 font-medium transition-colors"
          :class="!showAllKinds ? 'bg-white text-zinc-900 shadow-xs' : 'text-zinc-500 hover:text-zinc-800'"
          @click="toggleScope(false)"
        >
          仅当前模块
        </button>
        <button
          type="button"
          class="rounded-md px-2.5 py-1 font-medium transition-colors"
          :class="showAllKinds ? 'bg-white text-zinc-900 shadow-xs' : 'text-zinc-500 hover:text-zinc-800'"
          @click="toggleScope(true)"
        >
          全部信息库
        </button>
      </div>
    </div>

    <div class="thin-scrollbar min-h-[260px] max-h-[420px] flex-1 overflow-y-auto p-4">
      <div v-if="loading" class="flex min-h-[220px] items-center justify-center gap-2 text-xs text-zinc-500">
        <LoaderCircle class="h-4 w-4 animate-spin" />
        <span>正在加载信息库...</span>
      </div>
      <div v-else-if="error" class="flex min-h-[220px] flex-col items-center justify-center gap-3 text-center">
        <p class="text-xs text-red-600">{{ error }}</p>
        <Button size="sm" variant="outline" @click="fetchFragments">重新加载</Button>
      </div>
      <div v-else-if="!items.length" class="flex min-h-[220px] flex-col items-center justify-center gap-2 text-center">
        <p class="text-sm font-medium text-zinc-700">暂无匹配的信息条目</p>
        <p class="max-w-xs text-xs text-zinc-500">你可以在信息库中沉淀工作、项目、教育与技能片段，随时一键复用到任意简历。</p>
        <Button size="sm" variant="outline" class="mt-2" @click="emit('manage')">
          <ExternalLink class="h-3.5 w-3.5" />
          前往信息库
        </Button>
      </div>
      <div v-else class="space-y-2">
        <button
          v-for="item in items"
          :key="item.id"
          type="button"
          class="flex w-full items-start gap-3 rounded-xl border p-3.5 text-left transition-colors"
          :class="selectedIds.includes(item.id) ? 'border-zinc-900 bg-zinc-50/90' : 'border-zinc-200/80 bg-white hover:border-zinc-300'"
          @click="toggleItem(item.id)"
        >
          <span
            class="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border transition-colors"
            :class="selectedIds.includes(item.id) ? 'border-zinc-900 bg-zinc-900 text-white' : 'border-zinc-300 bg-white'"
          >
            <Check v-if="selectedIds.includes(item.id)" class="h-3 w-3 stroke-[2.5]" />
          </span>
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="truncate text-sm font-semibold text-zinc-900">{{ item.title || "未命名条目" }}</span>
              <span class="rounded bg-zinc-100 px-1.5 py-0.5 text-xs font-medium text-zinc-600">{{ item.kind_label }}</span>
              <span v-if="item.is_default" class="rounded bg-emerald-50 px-1.5 py-0.5 text-xs font-medium text-emerald-700">默认</span>
            </div>
            <p v-if="item.summary" class="mt-1 line-clamp-2 text-xs leading-5 text-zinc-500">{{ item.summary }}</p>
          </div>
        </button>
      </div>
    </div>

    <template #footer>
      <div class="flex items-center justify-between gap-3 border-t border-zinc-100 bg-white px-5 py-3.5">
        <button
          type="button"
          class="inline-flex items-center gap-1 text-xs font-medium text-zinc-500 transition-colors hover:text-zinc-900"
          @click="emit('manage')"
        >
          <ExternalLink class="h-3.5 w-3.5" />
          管理信息库
        </button>
        <div class="flex items-center gap-2">
          <Button size="sm" variant="outline" :disabled="applying" @click="emit('update:open', false)">取消</Button>
          <Button size="sm" :disabled="!selectedIds.length || applying" @click="submitApply">
            <LoaderCircle v-if="applying" class="h-3.5 w-3.5 animate-spin" />
            <span>{{ applying ? "导入中..." : `导入所选 (${selectedIds.length})` }}</span>
          </Button>
        </div>
      </div>
    </template>
  </AppDialog>
</template>
