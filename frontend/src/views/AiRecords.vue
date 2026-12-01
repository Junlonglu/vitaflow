<script setup lang="ts">
import { errorMessage } from "@/utils/errorText"
import { computed, onMounted, ref } from "vue"
import { RouterLink } from "vue-router"
import { Activity, ArrowRight, KeyRound, LoaderCircle, ScrollText, TicketCheck } from "lucide-vue-next"
import WorkspacePage from "@/components/workspace/WorkspacePage.vue"
import Button from "@/components/ui/button/Button.vue"
import FlowPointIcon from "@/components/ui/FlowPointIcon.vue"
import Select from "@/components/ui/select/Select.vue"
import { formatPlatformModelPrice } from "@/composables/useChatModels"
import { useUserStore } from "@/stores/user"
import { showGlobalToast } from "@/utils/toast"
import { sanitizeRichHtml } from "@/lib/sanitize"
import {
  getAiCapabilityApi,
  getFlowPointSummaryApi,
  getFlowPointTransactionsApi,
  getMyAiRecordsApi,
  redeemFlowPointsApi,
  type AiChatModelOption,
  type AiRecord,
  type FlowPointSummary,
  type FlowPointTransaction,
} from "@/api/ai"

type TabKey = "records" | "points"
type PageData<T> = { items: T[]; total: number; page: number; page_size: number }

const userStore = useUserStore()

const tabs: Array<{ key: TabKey; label: string; icon: any }> = [
  { key: "records", label: "调用记录", icon: Activity },
  { key: "points", label: "消费明细", icon: FlowPointIcon },
]

const recordFilterOptions = [
  { value: "", label: "全部任务" },
  { value: "ai_chat", label: "简历对话" },
  { value: "import_resume", label: "导入简历" },
  { value: "generate_resume", label: "AI 简历生成" },
]

const pointFilterOptions = [
  { value: "", label: "全部流水" },
  { value: "ai_chat", label: "简历对话" },
  { value: "import_resume", label: "导入简历" },
  { value: "generate_resume", label: "AI 简历生成" },
  { value: "redeem", label: "兑换码充值" },
  { value: "signup_gift", label: "注册赠送" },
  { value: "admin_grant_all", label: "全员发放" },
  { value: "admin_grant_all_revoke", label: "全员发放撤回" },
  { value: "admin_adjust", label: "管理员调整" },
]

const featureLabels: Record<string, string> = {
  generate_resume: "AI 简历生成",
  import_resume: "导入简历",
  ai_chat: "简历对话",
  resume_score: "简历诊断",
  jd_optimize: "JD 匹配",
  resume_translate: "简历翻译",
  section_optimize: "AI 润色",
  redeem: "兑换码充值",
  admin_grant_all: "全员发放",
  admin_grant_all_revoke: "全员发放撤回",
  admin_adjust: "管理员调整",
  signup_gift: "注册赠送",
}

const activeTab = ref<TabKey>("records")
const summary = ref<FlowPointSummary | null>(null)
const chatModels = ref<AiChatModelOption[]>([])
const records = ref<PageData<AiRecord>>({ items: [], total: 0, page: 1, page_size: 10 })
const transactions = ref<PageData<FlowPointTransaction>>({ items: [], total: 0, page: 1, page_size: 10 })
const loading = ref(false)
const redeeming = ref(false)
const error = ref("")
const redeemCode = ref("")
const featureType = ref("")

const rules = computed(() => summary.value?.rules || [])
const balance = computed(() => summary.value?.balance ?? 0)
const earned = computed(() => summary.value?.earned ?? 0)
const spent = computed(() => summary.value?.spent ?? 0)
const activeFilterOptions = computed(() => (activeTab.value === "records" ? recordFilterOptions : pointFilterOptions))

function formatDate(value?: string) {
  return value ? new Intl.DateTimeFormat("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(value)) : ""
}

function formatTokens(value?: number | null) {
  const num = Number(value || 0)
  return num > 0 ? num.toLocaleString("zh-CN") : "—"
}

function totalPages(data: PageData<unknown>) {
  return Math.max(1, Math.ceil(data.total / data.page_size))
}

function pageRangeText(data: PageData<unknown>) {
  if (!data.total) return "共 0 条"
  const start = (data.page - 1) * data.page_size + 1
  const end = Math.min(data.page * data.page_size, data.total)
  return `第 ${start}-${end} 条，共 ${data.total} 条`
}

function resumeDisplayName(item: AiRecord, fallback = "—") {
  if (item.resume_title) return item.resume_title
  if (item.resume_id) return `已删除简历 #${item.resume_id}`
  return fallback
}

function isByokRecord(item: AiRecord) {
  const input = (item.input_data || {}) as Record<string, unknown>
  if (input.billing_mode === "byok") return true
  if (input.billing_mode === "platform") return false
  if (input.byok || input.user_model_id) return true
  if (input.billing_mode == null) {
    return item.task_type === "ai_chat" && item.status === "success" && Number(item.points_used || 0) === 0
  }
  return false
}

function modelCaption(item: { model_name?: string | null }) {
  return item.model_name ? `模型：${item.model_name}` : ""
}

function statusText(status: string) {
  if (status === "success") return "成功"
  if (status === "failed") return "失败"
  if (status === "running") return "进行中"
  return "等待中"
}

function statusClass(status: string) {
  if (status === "success") return "bg-emerald-50 text-emerald-700 ring-emerald-200"
  if (status === "failed") return "bg-red-50 text-red-700 ring-red-200"
  if (status === "running") return "bg-blue-50 text-blue-700 ring-blue-200"
  return "bg-zinc-100 text-zinc-600 ring-zinc-200"
}

let summarySeq = 0
let recordsSeq = 0
let transactionsSeq = 0
let loadingSeq = 0

async function loadSummary() {
  const seq = ++summarySeq
  const [pointSummary, capability] = await Promise.all([
    getFlowPointSummaryApi(),
    getAiCapabilityApi().catch(() => null),
  ])
  if (seq !== summarySeq) return
  summary.value = pointSummary
  chatModels.value = capability?.chat_models || []
}

async function loadRecords(page = records.value.page, opSeq?: number) {
  const seq = ++recordsSeq
  const res = await getMyAiRecordsApi({ page, page_size: records.value.page_size, task_type: featureType.value || undefined })
  if (seq !== recordsSeq || (opSeq !== undefined && opSeq !== loadingSeq)) return
  records.value = res
}

async function loadTransactions(page = transactions.value.page, opSeq?: number) {
  const seq = ++transactionsSeq
  const res = await getFlowPointTransactionsApi({ page, page_size: transactions.value.page_size, feature_type: featureType.value || undefined })
  if (seq !== transactionsSeq || (opSeq !== undefined && opSeq !== loadingSeq)) return
  transactions.value = res
}

async function runPageLoad(action: (seq: number) => Promise<void>) {
  const seq = ++loadingSeq
  loading.value = true
  error.value = ""
  try {
    await action(seq)
  } catch (err: unknown) {
    if (seq !== loadingSeq) return
    error.value = errorMessage(err, "数据加载失败")
  } finally {
    if (seq === loadingSeq) loading.value = false
  }
}

function resetPages() {
  records.value.page = 1
  transactions.value.page = 1
}

async function refresh() {
  const seq = ++loadingSeq
  const tab = activeTab.value
  loading.value = true
  error.value = ""
  try {
    await loadSummary()
    if (seq !== loadingSeq) return
    if (tab === "records") await loadRecords(1, seq)
    if (tab === "points") await loadTransactions(1, seq)
  } catch (err: unknown) {
    if (seq !== loadingSeq) return
    error.value = errorMessage(err, "数据加载失败")
  } finally {
    if (seq === loadingSeq) loading.value = false
  }
}

async function switchTab(tab: TabKey) {
  activeTab.value = tab
  const validValues = (tab === "records" ? recordFilterOptions : pointFilterOptions).map((item) => item.value)
  if (!validValues.includes(featureType.value)) {
    featureType.value = ""
  }
  await refresh()
}

async function changeRecordsPage(page: number) {
  await runPageLoad((seq) => loadRecords(page, seq))
}

async function changeTransactionsPage(page: number) {
  await runPageLoad((seq) => loadTransactions(page, seq))
}

async function changeFeatureFilter() {
  resetPages()
  await refresh()
}

async function redeem() {
  const code = redeemCode.value.trim()
  if (!code || redeeming.value) return
  redeeming.value = true
  error.value = ""
  try {
    const result = await redeemFlowPointsApi(code)
    showGlobalToast(`兑换成功，获得 ${result.points} Flow Points`, "success")
    redeemCode.value = ""
    await Promise.all([loadSummary(), loadTransactions(1), userStore.getUserInfo().catch(() => null)])
  } catch (err: unknown) {
    showGlobalToast(errorMessage(err, "兑换失败"), "error")
  } finally {
    redeeming.value = false
  }
}

function formatRuleCost(rule: any): string {
  if (rule.feature_type === "ai_chat" || rule.display_name === "AI 对话") {
    return "按所选平台模型单价计费（自带模型 0 点）"
  }
  const base = rule.points_per_call || 0
  const inputRate = rule.points_per_million_input_tokens ?? rule.points_per_million_tokens ?? 0
  const outputRate = rule.points_per_million_output_tokens ?? rule.points_per_million_tokens ?? 0
  const parts: string[] = []
  if (base > 0) parts.push(`每次 ${base} 点`)
  if (inputRate > 0) parts.push(`输入 ${inputRate} 点/百万Tokens`)
  if (outputRate > 0) parts.push(`输出 ${outputRate} 点/百万Tokens`)
  if (parts.length) {
    return parts.join(" + ")
  }
  return "按实际使用扣减"
}

onMounted(() => refresh())
</script>

<template>
  <WorkspacePage>
    <main class="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:py-12">
      <header class="mb-7">
        <h1 class="text-2xl sm:text-3xl font-semibold tracking-tight text-zinc-950">Flow Points</h1>
        <p class="mt-1.5 text-sm text-zinc-500">管理 Flow Points 余额、兑换充值，以及查看平台模型费率与调用账单。</p>
      </header>

      <div v-if="error" class="mb-5 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{{ error }}</div>

      <section class="grid gap-4 lg:grid-cols-[1.1fr_1fr]">
        <div class="flex flex-col overflow-hidden rounded-xl border border-zinc-200 bg-white">
          <div class="flex items-start justify-between gap-4 sm:gap-6 p-5 sm:p-6">
            <div class="min-w-0 flex-1">
              <p class="text-sm font-medium text-zinc-500">当前余额</p>
              <p class="mt-3 text-5xl font-semibold tracking-tight tabular-nums text-zinc-950">{{ balance }}</p>
              <div class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-zinc-500">
                <span>累计获得 <strong class="font-semibold tabular-nums text-zinc-800">{{ earned }}</strong> 点</span>
                <span>累计消耗 <strong class="font-semibold tabular-nums text-zinc-800">{{ spent }}</strong> 点</span>
              </div>
              <div class="ai-records-hint mt-3 text-sm text-zinc-700 break-words whitespace-pre-wrap" v-html="sanitizeRichHtml(summary?.hint) || '1 元约等于 100 Flow Points，具体扣点以后台规则为准。'"></div>
            </div>
            <span class="relative flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-white text-blue-600 border border-zinc-100 ring-1 ring-blue-600/10 hover:scale-[1.02] transition duration-100 group">
              <FlowPointIcon class="relative h-7 w-7 text-blue-600 transform group-hover:rotate-3 transition-transform duration-100" />
            </span>
          </div>

          <div class="mt-auto border-t border-zinc-100 bg-zinc-50/70 p-4 space-y-3">
            <div class="flex flex-col gap-3 sm:flex-row">
              <input v-model="redeemCode" type="text" class="h-11 w-full sm:flex-1 rounded-lg border border-zinc-200 bg-white px-4 text-sm text-zinc-900 outline-none transition-colors placeholder:text-zinc-400 focus:border-zinc-400 focus:ring-1 focus:ring-zinc-400" placeholder="输入 Flow Points 兑换码" @keyup.enter="redeem" />
              <Button class="h-11 px-5" :disabled="redeeming || !redeemCode.trim()" @click="redeem">
                <LoaderCircle v-if="redeeming" class="h-4 w-4 animate-spin" />
                <TicketCheck v-else class="h-4 w-4" />
                立即兑换
              </Button>
            </div>
            <div class="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-200/70 bg-white px-3 py-2 text-xs text-zinc-600">
              <span class="flex items-center gap-1.5">
                <KeyRound class="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                <span>接入自带模型（BYOK）进行简历对话消耗 <strong class="text-zinc-900">0 点</strong></span>
              </span>
              <RouterLink to="/workspace/settings" class="inline-flex items-center gap-1 font-medium text-zinc-900 hover:underline underline-offset-4">
                去配置模型
                <ArrowRight class="h-3 w-3" />
              </RouterLink>
            </div>
          </div>
        </div>

        <div class="rounded-xl border border-zinc-200 bg-white p-5 space-y-4">
          <div class="flex items-center gap-2">
            <ScrollText class="h-4 w-4 text-zinc-500" />
            <h2 class="font-semibold text-zinc-900">扣点规则与模型费率</h2>
          </div>

          <div class="grid gap-2 sm:grid-cols-2">
            <div v-for="rule in rules" :key="rule.feature_type" class="rounded-xl bg-zinc-50 px-3.5 py-2.5">
              <p class="text-xs font-medium text-zinc-900">{{ rule.display_name }}</p>
              <p class="mt-1 text-xs leading-relaxed text-zinc-500">{{ formatRuleCost(rule) }}</p>
            </div>
          </div>

          <div v-if="chatModels.length" class="border-t border-zinc-100 pt-3">
            <p class="mb-2 text-xs font-medium text-zinc-500">平台对话模型单价对照</p>
            <div class="max-h-44 overflow-y-auto rounded-lg border border-zinc-100">
              <table class="w-full text-left text-xs">
                <thead class="bg-zinc-50 text-zinc-500">
                  <tr>
                    <th class="px-3 py-2 font-medium">模型</th>
                    <th class="px-3 py-2 font-medium">参考费率</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-zinc-100">
                  <tr v-for="model in chatModels" :key="model.id">
                    <td class="px-3 py-2 font-medium text-zinc-800">
                      <span>{{ model.name }}</span>
                      <span v-if="model.supports_multimodal" class="ml-1.5 rounded bg-zinc-100 px-1 py-0.5 text-xs font-normal text-zinc-500">识图</span>
                    </td>
                    <td class="px-3 py-2 text-zinc-500">{{ formatPlatformModelPrice(model) || "按平台默认计费" }}</td>
                  </tr>
                  <tr>
                    <td class="px-3 py-2 font-medium text-zinc-800">自带模型（BYOK）</td>
                    <td class="px-3 py-2 text-emerald-700 font-medium">0 点（使用自带密钥）</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>

      <section class="mt-6 overflow-hidden rounded-xl border border-zinc-200 bg-white">
        <div class="flex flex-col gap-3 border-b border-zinc-100 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div class="flex w-full sm:w-auto bg-zinc-100 p-1 rounded-full">
            <button v-for="tab in tabs" :key="tab.key" type="button" class="flex-1 sm:flex-none inline-flex h-8 sm:h-9 items-center justify-center gap-1 sm:gap-1.5 rounded-full px-3 sm:px-4 text-xs sm:text-sm font-medium transition-colors duration-100 whitespace-nowrap" :class="activeTab === tab.key ? 'bg-zinc-900 text-white' : 'text-zinc-600 hover:text-zinc-900'" @click="switchTab(tab.key)">
              <component :is="tab.icon" class="h-3.5 w-3.5" />
              {{ tab.label }}
            </button>
          </div>
          <div class="w-full sm:w-44 shrink-0">
            <Select v-model="featureType" :options="activeFilterOptions" class="w-full h-9 sm:h-10 rounded-lg bg-zinc-50 border-zinc-200 text-xs sm:text-sm" @change="changeFeatureFilter" />
          </div>
        </div>

        <div v-if="loading" class="flex h-72 items-center justify-center text-sm text-zinc-400">
          <LoaderCircle class="mr-2 h-4 w-4 animate-spin" />
          正在加载
        </div>

        <div v-else-if="activeTab === 'records'">
          <div class="overflow-x-auto">
            <table class="w-full min-w-[840px] text-left text-sm">
              <thead class="bg-zinc-50 text-xs text-zinc-500">
                <tr>
                  <th class="px-5 py-3">功能与模型</th>
                  <th class="px-5 py-3">简历</th>
                  <th class="px-5 py-3">消费</th>
                  <th class="px-5 py-3">Tokens</th>
                  <th class="px-5 py-3">状态</th>
                  <th class="px-5 py-3">时间</th>
                  <th class="px-5 py-3">错误</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in records.items" :key="item.id" class="border-t border-zinc-100">
                  <td class="px-5 py-4 whitespace-nowrap">
                    <div class="flex items-center gap-1.5">
                      <p class="font-medium text-zinc-900">{{ item.task_label }}</p>
                      <span v-if="isByokRecord(item)" class="rounded bg-emerald-50 px-1.5 py-0.5 text-xs font-medium text-emerald-700">自带模型</span>
                    </div>
                    <p v-if="modelCaption(item)" class="mt-1 text-xs font-normal text-zinc-400">{{ modelCaption(item) }}</p>
                  </td>
                  <td class="px-5 py-4 text-zinc-500">{{ resumeDisplayName(item) }}</td>
                  <td class="px-5 py-4 whitespace-nowrap">
                    <span class="whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold" :class="isByokRecord(item) ? 'bg-emerald-50 text-emerald-700' : 'bg-blue-50 text-blue-700'">
                      {{ item.points_used }} 点
                    </span>
                  </td>
                  <td class="px-5 py-4 tabular-nums text-zinc-500">{{ formatTokens(item.tokens_used) }}</td>
                  <td class="px-5 py-4 whitespace-nowrap"><span class="whitespace-nowrap rounded-full px-2 py-1 text-xs ring-1 ring-inset" :class="statusClass(item.status)">{{ statusText(item.status) }}</span></td>
                  <td class="px-5 py-4 text-zinc-500 whitespace-nowrap">{{ formatDate(item.create_time) }}</td>
                  <td class="max-w-64 truncate px-5 py-4 text-xs text-red-600" :title="item.error_message">{{ item.error_message || '—' }}</td>
                </tr>
                <tr v-if="!records.items.length"><td colspan="7" class="h-56 text-center text-zinc-400">暂无调用记录</td></tr>
              </tbody>
            </table>
          </div>
          <footer v-if="records.total > records.page_size" class="flex items-center justify-between gap-3 border-t border-zinc-100 px-5 py-3 text-sm text-zinc-500">
            <span>{{ pageRangeText(records) }} · 第 {{ records.page }} / {{ totalPages(records) }} 页</span>
            <div class="flex gap-2">
              <Button variant="outline" size="sm" :disabled="loading || records.page <= 1" @click="changeRecordsPage(records.page - 1)">上一页</Button>
              <Button variant="outline" size="sm" :disabled="loading || records.page >= totalPages(records)" @click="changeRecordsPage(records.page + 1)">下一页</Button>
            </div>
          </footer>
        </div>

        <div v-else>
          <div class="overflow-x-auto">
            <table class="w-full min-w-[820px] text-left text-sm">
              <thead class="bg-zinc-50 text-xs text-zinc-500">
                <tr>
                  <th class="px-5 py-3">类型</th>
                  <th class="px-5 py-3">变动</th>
                  <th class="px-5 py-3">余额</th>
                  <th class="px-5 py-3">Tokens</th>
                  <th class="px-5 py-3">说明</th>
                  <th class="px-5 py-3">时间</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in transactions.items" :key="item.id" class="border-t border-zinc-100">
                  <td class="px-5 py-4 whitespace-nowrap">
                    <p class="font-medium text-zinc-900">{{ featureLabels[item.feature_type] || item.feature_type }}</p>
                    <p v-if="modelCaption(item)" class="mt-1 text-xs font-normal text-zinc-400">{{ modelCaption(item) }}</p>
                  </td>
                  <td class="px-5 py-4 whitespace-nowrap"><span class="font-semibold tabular-nums" :class="item.points_delta >= 0 ? 'text-emerald-700' : 'text-red-600'">{{ item.points_delta > 0 ? '+' : '' }}{{ item.points_delta }}</span></td>
                  <td class="px-5 py-4 tabular-nums text-zinc-500">{{ item.balance_after }}</td>
                  <td class="px-5 py-4 tabular-nums text-zinc-500">{{ formatTokens(item.tokens_used) }}</td>
                  <td class="px-5 py-4 text-zinc-500">{{ item.description }}</td>
                  <td class="px-5 py-4 text-zinc-500 whitespace-nowrap">{{ formatDate(item.create_time) }}</td>
                </tr>
                <tr v-if="!transactions.items.length"><td colspan="6" class="h-56 text-center text-zinc-400">暂无扣点流水</td></tr>
              </tbody>
            </table>
          </div>
          <footer v-if="transactions.total > transactions.page_size" class="flex items-center justify-between gap-3 border-t border-zinc-100 px-5 py-3 text-sm text-zinc-500">
            <span>{{ pageRangeText(transactions) }} · 第 {{ transactions.page }} / {{ totalPages(transactions) }} 页</span>
            <div class="flex gap-2">
              <Button variant="outline" size="sm" :disabled="loading || transactions.page <= 1" @click="changeTransactionsPage(transactions.page - 1)">上一页</Button>
              <Button variant="outline" size="sm" :disabled="loading || transactions.page >= totalPages(transactions)" @click="changeTransactionsPage(transactions.page + 1)">下一页</Button>
            </div>
          </footer>
        </div>
      </section>
    </main>
  </WorkspacePage>
</template>

<style scoped>
.ai-records-hint :deep(h1), .ai-records-hint :deep(h2), .ai-records-hint :deep(h3), .ai-records-hint :deep(h4) { margin: .5em 0 .25em; color: var(--wb-n-900); font-weight: 700; line-height: 1.35; }
.ai-records-hint :deep(h1) { font-size: 1.25rem; }
.ai-records-hint :deep(h2) { font-size: 1.1rem; }
.ai-records-hint :deep(h3) { font-size: 1rem; }
.ai-records-hint :deep(p) { margin: .25em 0; }
.ai-records-hint :deep(ul), .ai-records-hint :deep(ol) { margin: .3em 0; padding-left: 1.5rem; }
.ai-records-hint :deep(ul) { list-style: disc; }
.ai-records-hint :deep(ol) { list-style: decimal; }
.ai-records-hint :deep(blockquote) { margin: .4em 0; border-left: 3px solid var(--wb-n-300); background: var(--wb-n-50); padding: .4rem .7rem; color: var(--wb-n-600); }
.ai-records-hint :deep(s), .ai-records-hint :deep(strike), .ai-records-hint :deep(del), .ai-records-hint :deep(span[style*="line-through"]) { text-decoration: line-through !important; text-decoration-line: line-through !important; }
.ai-records-hint :deep(u) { text-decoration: underline; }
.ai-records-hint :deep(b), .ai-records-hint :deep(strong) { font-weight: bold; }
.ai-records-hint :deep(i), .ai-records-hint :deep(em) { font-style: italic; }
.ai-records-hint :deep(a) { color: #2563eb; font-weight: 500; text-decoration: underline; text-underline-offset: 4px; text-decoration-color: rgba(37, 99, 235, 0.3); text-decoration-thickness: 1.5px; transition: all 0.2s ease; }
.ai-records-hint :deep(a:hover) { color: #1d4ed8; text-decoration-color: #2563eb; }
.ai-records-hint :deep(img) { display: inline-block; max-width: 100%; height: auto; margin: .5rem 0; border-radius: .5rem; }
.ai-records-hint :deep(img[data-size="25"]) { width: 25%; }
.ai-records-hint :deep(img[data-size="50"]) { width: 50%; }
.ai-records-hint :deep(img[data-size="75"]) { width: 75%; }
.ai-records-hint :deep(img[data-size="100"]) { width: 100%; }
</style>
