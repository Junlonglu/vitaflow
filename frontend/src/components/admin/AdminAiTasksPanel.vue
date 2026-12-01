<script setup lang="ts">
/**
 * AI 任务面板。
 *
 * 这张表本质是「计费与客诉的底层事实表」：谁、什么时候、扣了多少点、用了多少
 * token、为什么失败。成功任务 99% 的时间不需要人看，所以默认视图是「异常」，
 * 成功记录通过「全部」查看。
 *
 * 列表只保留 6 列（异常视图多一列错误摘要），token 明细、环节耗时、错误全文
 * 收进详情抽屉；筛选一律下拉即重查，保持原交互。
 */
import { computed, onMounted, ref, watch } from "vue"
import { Download, GitBranch, RefreshCw, Search } from "lucide-vue-next"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"
import SegmentedTabs from "@/components/ui/tabs/SegmentedTabs.vue"
import Select from "@/components/ui/select/Select.vue"
import PaginationFooter from "@/components/ui/pagination/PaginationFooter.vue"
import Button from "@/components/ui/button/Button.vue"
import {
  exportAdminAiTasksApi,
  getAdminAiTaskTraceApi,
  getAdminAiTasksApi,
  type AdminAiTask,
  type AdminAiTaskTraceDetail,
  type PageData,
} from "@/api/admin"
import {
  ADMIN_PAGE_SIZE_DEFAULT,
  ADMIN_PAGE_SIZE_OPTIONS,
  aiTaskFeatureText,
  aiTaskModuleText,
  aiTaskResumeText,
  formatDate,
  formatMs,
  formatNumber,
  formatTokenNumber,
  modelDisplay,
  modelSecondaryText,
  statusClass,
  statusText,
  tokenUsage,
} from "@/utils/adminFormat"
import { useAdminModelFilter } from "@/composables/useAdminModelFilter"
import { errorMessage } from "@/utils/errorText"
import { showGlobalToast } from "@/utils/toast"

const props = defineProps<{ refreshToken?: number; initialQuery?: Record<string, string> }>()

const data = ref<PageData<AdminAiTask>>({ items: [], total: 0, page: 1, page_size: ADMIN_PAGE_SIZE_DEFAULT })
const loading = ref(false)
const error = ref("")
const exporting = ref(false)
const initQ = props.initialQuery || {}
const keyword = ref(initQ.keyword || "")
const initialView = initQ.view === "all" || keyword.value.trim().length > 0 ? "all" : "failed"
const view = ref<"failed" | "all">(initQ.status === "failed" ? "failed" : initialView)
const statusFilter = ref(initQ.status && initQ.status !== "failed" ? initQ.status : "")
const typeFilter = ref(initQ.task_type || "")
const modelFilter = ref("")
const rangeFilter = ref(initQ.range || (keyword.value ? "all" : "7d"))
const pageSize = ref(ADMIN_PAGE_SIZE_DEFAULT)
const detail = ref<AdminAiTask | null>(null)
const traceLoading = ref(false)
const traceError = ref("")
const traceDetail = ref<AdminAiTaskTraceDetail | null>(null)

// 「异常」视图固定只看失败；「全部」视图才允许再按状态细分
const statusOptions = [
  { label: "全部状态", value: "" },
  { label: "成功", value: "success" },
  { label: "失败", value: "failed" },
  { label: "处理中", value: "pending" },
]

const rangeOptions = [
  { label: "近 7 天", value: "7d" },
  { label: "今天", value: "today" },
  { label: "近 30 天", value: "30d" },
  { label: "近 90 天", value: "90d" },
  { label: "全部时间", value: "all" },
]

const typeOptions = [
  { label: "全部 AI 功能", value: "" },
  { label: "AI 智能生成", value: "generate_resume" },
  { label: "导入简历", value: "import_resume" },
  { label: "简历诊断", value: "resume_score" },
  { label: "JD 优化", value: "jd_optimize" },
  { label: "简历翻译", value: "resume_translate" },
  { label: "模块润色", value: "section_optimize" },
  { label: "AI 助手对话", value: "ai_chat" },
]

const viewItems = computed(() => [
  { value: "failed", label: "异常" },
  { value: "all", label: "全部" },
])

const { options: modelOptions, ensureLoaded: ensureModels } = useAdminModelFilter()

const effectiveStatus = computed(() => (view.value === "failed" ? "failed" : statusFilter.value))

function queryParams(): Record<string, unknown> {
  return {
    status: effectiveStatus.value || undefined,
    task_type: typeFilter.value || undefined,
    model: modelFilter.value || undefined,
    range: rangeFilter.value,
    keyword: keyword.value.trim() || undefined,
  }
}

let traceSeq = 0
let loadSeq = 0

function closeDetail() {
  ++traceSeq
  detail.value = null
  traceLoading.value = false
  traceError.value = ""
  traceDetail.value = null
}

async function openDetail(item: AdminAiTask) {
  ++traceSeq
  detail.value = item
  traceLoading.value = false
  traceDetail.value = null
  traceError.value = ""
  if (item.task_type === "ai_chat" || item.turn_id) {
    await loadTrace(item.id)
  }
}

async function loadTrace(taskId: number) {
  const seq = ++traceSeq
  traceLoading.value = true
  traceError.value = ""
  try {
    const res = await getAdminAiTaskTraceApi(taskId)
    if (seq === traceSeq && detail.value?.id === taskId) {
      traceDetail.value = res
    }
  } catch (err: unknown) {
    if (seq === traceSeq && detail.value?.id === taskId) {
      traceError.value = errorMessage(err, "决策轨迹加载失败")
    }
  } finally {
    if (seq === traceSeq && detail.value?.id === taskId) {
      traceLoading.value = false
    }
  }
}

function traceEventLabel(event: Record<string, unknown>): string {
  const tool = typeof event.tool === "string" ? event.tool : ""
  const name = typeof event.name === "string" ? event.name : ""
  const type = typeof event.type === "string" ? event.type : ""
  return tool || name || type || "事件"
}

function traceEventDuration(event: Record<string, unknown>): number | null {
  const raw = event.duration_ms ?? event.ms
  return typeof raw === "number" && Number.isFinite(raw) ? raw : null
}

async function load(page = 1) {
  const seq = ++loadSeq
  loading.value = true
  error.value = ""
  try {
    const res = await getAdminAiTasksApi({ page, page_size: pageSize.value, ...queryParams() })
    if (seq !== loadSeq) return
    data.value = res
  } catch (err: unknown) {
    if (seq !== loadSeq) return
    error.value = errorMessage(err, "AI 任务加载失败")
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

function changePageSize(value: number) {
  pageSize.value = value
  load(1)
}

function switchView(value: string) {
  view.value = value as "failed" | "all"
  load(1)
}

async function exportCsv() {
  if (exporting.value) return
  exporting.value = true
  try {
    const text = await exportAdminAiTasksApi(queryParams())
    // 后端已带 UTF-8 BOM，Excel 直接打开中文列名不会乱码
    const blob = new Blob([text], { type: "text/csv;charset=utf-8" })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement("a")
    anchor.href = url
    anchor.download = "ai-tasks.csv"
    anchor.click()
    URL.revokeObjectURL(url)
    showGlobalToast("已导出当前筛选结果")
  } catch (err: unknown) {
    showGlobalToast(errorMessage(err, "导出失败"), "error")
  } finally {
    exporting.value = false
  }
}

onMounted(async () => {
  await ensureModels()
  load()
})

watch(
  () => props.refreshToken,
  (value, prev) => {
    if (value !== undefined && value !== prev) load(data.value.page || 1)
  },
)
</script>

<template>
  <div>
    <div v-if="error" class="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-[13px] text-red-700">{{ error }}</div>

    <div class="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div class="flex flex-wrap items-center gap-2">
        <SegmentedTabs :model-value="view" :items="viewItems" label="视图" @update:model-value="switchView" />
        <div class="relative w-full sm:w-56">
          <Search class="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
          <input
            v-model="keyword"
            class="h-10 w-full rounded-lg border border-zinc-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-zinc-400"
            placeholder="用户名 / 邮箱 / 任务或回合 ID"
            @keyup.enter="load(1)"
          />
        </div>
        <div class="w-full sm:w-28">
          <Select v-model="rangeFilter" :options="rangeOptions" placeholder="近 7 天" class="h-10 w-full rounded-lg" @change="load(1)" />
        </div>
        <div v-if="view === 'all'" class="w-full sm:w-28">
          <Select v-model="statusFilter" :options="statusOptions" placeholder="全部状态" class="h-10 w-full rounded-lg" @change="load(1)" />
        </div>
        <div class="w-full sm:w-36">
          <Select v-model="typeFilter" :options="typeOptions" placeholder="全部功能" class="h-10 w-full rounded-lg" @change="load(1)" />
        </div>
        <div class="w-full sm:w-40">
          <Select v-model="modelFilter" :options="modelOptions" placeholder="全部模型" class="h-10 w-full rounded-lg" @change="load(1)" />
        </div>
        <Button size="sm" class="h-10 px-4" @click="load(1)">查询</Button>
      </div>
      <Button variant="outline" size="sm" :disabled="exporting || !data.total" @click="exportCsv">
        <Download class="h-4 w-4" />{{ exporting ? "导出中..." : "导出 CSV" }}
      </Button>
    </div>

    <div class="overflow-hidden rounded-xl border border-zinc-200 bg-white">
      <div v-if="loading" class="flex h-64 items-center justify-center text-sm text-zinc-400"><RefreshCw class="mr-2 h-4 w-4 animate-spin" />正在加载</div>
      <div v-else class="overflow-x-auto">
        <table class="w-full min-w-[880px] text-left text-sm">
          <thead>
            <tr class="border-b border-zinc-100 bg-zinc-50 text-xs whitespace-nowrap text-zinc-500">
              <th class="px-4 py-2.5 font-medium">时间</th>
              <th class="px-4 py-2.5 font-medium">用户 / 简历</th>
              <th class="px-4 py-2.5 font-medium">AI 功能</th>
              <th class="px-4 py-2.5 font-medium">模型</th>
              <th class="px-4 py-2.5 font-medium">扣点 / Token</th>
              <th class="px-4 py-2.5 font-medium">状态 / 耗时</th>
              <th v-if="view === 'failed'" class="px-4 py-2.5 font-medium">错误摘要</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in data.items"
              :key="item.id"
              class="cursor-pointer border-b border-zinc-50 transition-colors last:border-0 hover:bg-wb-hover"
              tabindex="0"
              @click="openDetail(item)"
              @keydown.enter.prevent="openDetail(item)"
            >
              <td class="px-4 py-3 whitespace-nowrap text-zinc-500">{{ formatDate(item.create_time) }}</td>
              <td class="max-w-[180px] px-4 py-3">
                <p class="truncate font-medium text-zinc-800">{{ item.username }}</p>
                <p class="mt-0.5 truncate text-xs text-zinc-400">
                  {{ aiTaskResumeText(item) }}
                </p>
              </td>
              <td class="max-w-[180px] px-4 py-3">
                <p class="truncate text-zinc-800">{{ aiTaskFeatureText(item) }}</p>
                <p v-if="aiTaskModuleText(item) !== '—'" class="mt-0.5 truncate text-xs text-zinc-400">{{ aiTaskModuleText(item) }}</p>
              </td>
              <td class="w-[200px] px-4 py-3">
                <p class="truncate text-zinc-800" :title="modelDisplay(item).display">{{ modelDisplay(item).display || "—" }}</p>
                <p v-if="modelSecondaryText(item)" class="mt-0.5 truncate text-xs text-zinc-400" :title="modelDisplay(item).raw">
                  {{ modelSecondaryText(item) }}
                </p>
              </td>
              <td class="px-4 py-3 whitespace-nowrap">
                <p class="tabular-nums text-zinc-800">{{ formatNumber(item.points_used) }} 点</p>
                <p class="mt-0.5 text-xs tabular-nums text-zinc-400">{{ formatTokenNumber(tokenUsage(item).total) }} tokens</p>
              </td>
              <td class="px-4 py-3 whitespace-nowrap">
                <span class="rounded-md px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset" :class="statusClass(item.status)">{{ statusText(item.status) }}</span>
                <p class="mt-1 text-xs tabular-nums text-zinc-400">{{ formatMs(item.duration_ms) }}</p>
              </td>
              <td v-if="view === 'failed'" class="max-w-[240px] px-4 py-3">
                <p class="truncate text-[13px] text-red-600" :title="item.error_message">{{ item.error_message || "—" }}</p>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="!data.items.length" class="flex flex-col items-center justify-center gap-2 py-16">
          <p class="text-sm text-zinc-400">{{ view === "failed" ? "这段时间没有失败任务" : "没有符合条件的任务" }}</p>
          <button v-if="view === 'failed'" type="button" class="text-[13px] text-zinc-500 underline-offset-2 hover:text-zinc-900 hover:underline" @click="switchView('all')">
            查看全部记录
          </button>
        </div>
      </div>

      <PaginationFooter
        v-if="data.total"
        :page="data.page"
        :total="data.total"
        :page-size="pageSize"
        :page-size-options="ADMIN_PAGE_SIZE_OPTIONS"
        @update:page="load($event)"
        @update:page-size="changePageSize"
        @change="load"
      />
    </div>

    <AppDialog
      :open="!!detail"
      title="任务详情"
      max-width-class="max-w-2xl"
      body-class="px-5 py-4 overflow-y-auto"
      @update:open="(val) => { if (!val) closeDetail() }"
    >
      <template v-if="detail">
        <div class="flex items-center gap-2">
          <h3 class="text-[15px] font-semibold text-zinc-900">{{ aiTaskFeatureText(detail) }}</h3>
          <span class="rounded-md px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset" :class="statusClass(detail.status)">{{ statusText(detail.status) }}</span>
          <span class="text-xs tabular-nums text-zinc-400">#{{ detail.id }}</span>
        </div>

        <dl class="mt-4 grid grid-cols-1 gap-x-6 gap-y-2 text-[13px] sm:grid-cols-2">
          <div class="flex gap-2"><dt class="w-16 shrink-0 text-zinc-400">用户</dt><dd class="min-w-0 truncate text-zinc-800">{{ detail.username }}（#{{ detail.user_id }}）</dd></div>
          <div class="flex gap-2"><dt class="w-16 shrink-0 text-zinc-400">简历</dt><dd class="min-w-0 truncate text-zinc-800">{{ aiTaskResumeText(detail) }}</dd></div>
          <div class="flex gap-2"><dt class="w-16 shrink-0 text-zinc-400">模型</dt><dd class="min-w-0 truncate text-zinc-800" :title="modelDisplay(detail).raw">{{ modelDisplay(detail).display || "—" }}</dd></div>
          <div class="flex gap-2"><dt class="w-16 shrink-0 text-zinc-400">耗时</dt><dd class="text-zinc-800 tabular-nums">{{ formatMs(detail.duration_ms) }}</dd></div>
          <div class="flex gap-2"><dt class="w-16 shrink-0 text-zinc-400">创建</dt><dd class="text-zinc-800">{{ formatDate(detail.create_time) }}</dd></div>
          <div class="flex gap-2"><dt class="w-16 shrink-0 text-zinc-400">更新</dt><dd class="text-zinc-800">{{ formatDate(detail.update_time) }}</dd></div>
        </dl>

        <div class="mt-4 rounded-lg bg-zinc-50 p-3">
          <p class="text-xs text-zinc-500">计费</p>
          <div class="mt-1.5 flex flex-wrap items-baseline gap-x-5 gap-y-1 text-[13px]">
            <span class="text-zinc-800">扣点 <strong class="tabular-nums">{{ formatNumber(detail.points_used) }}</strong></span>
            <span class="text-zinc-800">Token <strong class="tabular-nums">{{ formatTokenNumber(tokenUsage(detail).total) }}</strong></span>
            <span class="text-zinc-500">入 <strong class="tabular-nums text-zinc-800">{{ formatTokenNumber(tokenUsage(detail).input) }}</strong></span>
            <span class="text-zinc-500">出 <strong class="tabular-nums text-zinc-800">{{ formatTokenNumber(tokenUsage(detail).output) }}</strong></span>
          </div>
        </div>

        <div v-if="detail.error_message" class="mt-4">
          <p class="text-xs text-zinc-500">错误信息</p>
          <pre class="mt-1.5 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-red-50 p-3 text-xs leading-relaxed text-red-700">{{ detail.error_message }}</pre>
        </div>

        <div class="mt-4 rounded-lg border border-zinc-200 bg-white p-3.5">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5 text-xs font-semibold text-zinc-800">
              <GitBranch class="h-3.5 w-3.5 text-zinc-500" />
              <span>Agent 决策轨迹</span>
              <span v-if="detail.turn_id" class="font-mono font-normal text-zinc-400">Turn #{{ detail.turn_id }}</span>
            </div>
            <button
              v-if="!traceLoading && !traceDetail"
              type="button"
              class="text-xs font-medium text-zinc-600 underline-offset-2 hover:text-zinc-900 hover:underline"
              @click="loadTrace(detail.id)"
            >
              加载轨迹
            </button>
          </div>

          <div v-if="traceLoading" class="mt-3 flex items-center gap-2 text-xs text-zinc-400">
            <RefreshCw class="h-3.5 w-3.5 animate-spin" />正在查询回合轨迹…
          </div>
          <p v-else-if="traceError" class="mt-2 text-xs text-red-600">{{ traceError }}</p>
          <template v-else-if="traceDetail?.trace">
            <div class="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
              <span class="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-xs text-zinc-700">{{ traceDetail.trace.trace_id.slice(0, 12) }}</span>
              <span v-if="traceDetail.trace.outcome" class="rounded bg-zinc-100 px-1.5 py-0.5 text-zinc-700">结果：{{ traceDetail.trace.outcome }}</span>
              <span class="tabular-nums">共 {{ traceDetail.trace.event_count }} 个事件</span>
              <template v-if="traceDetail.trace.prompt_versions">
                <span
                  v-for="(ver, key) in traceDetail.trace.prompt_versions"
                  :key="key"
                  class="rounded border border-zinc-200 bg-zinc-50 px-1.5 py-0.5 font-mono text-xs text-zinc-600"
                >{{ key }}={{ ver }}</span>
              </template>
            </div>
            <ol v-if="traceDetail.trace.events.length" class="mt-3 max-h-60 space-y-1.5 overflow-auto pr-1">
              <li
                v-for="(evt, idx) in traceDetail.trace.events"
                :key="idx"
                class="flex items-start justify-between gap-2 rounded-md border border-zinc-100 bg-zinc-50/70 px-2.5 py-2 text-xs"
              >
                <div class="min-w-0 flex-1">
                  <div class="flex flex-wrap items-center gap-1.5">
                    <span class="font-mono text-xs text-zinc-400">{{ idx + 1 }}.</span>
                    <span class="font-medium text-zinc-800">{{ traceEventLabel(evt) }}</span>
                    <span
                      v-if="evt.ok === false"
                      class="rounded bg-red-50 px-1.5 py-0.5 text-xs font-medium text-red-700"
                    >{{ evt.category || "失败" }}</span>
                    <span
                      v-else-if="evt.ok === true"
                      class="rounded bg-emerald-50 px-1.5 py-0.5 text-xs font-medium text-emerald-700"
                    >成功</span>
                  </div>
                  <p v-if="evt.error || evt.message" class="mt-1 break-words text-xs text-zinc-600">{{ evt.error || evt.message }}</p>
                </div>
                <span v-if="traceEventDuration(evt) !== null" class="shrink-0 font-mono text-xs tabular-nums text-zinc-500">
                  {{ formatMs(traceEventDuration(evt)) }}
                </span>
              </li>
            </ol>
            <p v-else class="mt-2 text-xs text-zinc-400">该轨迹未记录细粒度事件。</p>
          </template>
          <p v-else-if="traceDetail" class="mt-2 text-xs text-zinc-400">未找到关联的 Agent 轨迹（非对话任务或尚未落库）。</p>
        </div>
      </template>
    </AppDialog>
  </div>
</template>
