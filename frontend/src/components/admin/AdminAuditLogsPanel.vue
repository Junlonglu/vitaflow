<script setup lang="ts">
/**
 * 操作审计面板：记录后台管理员的所有关键写操作及变更前后快照。
 */
import { onMounted, ref, watch } from "vue"
import { Eye, RefreshCw, Search } from "lucide-vue-next"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"
import Button from "@/components/ui/button/Button.vue"
import Select from "@/components/ui/select/Select.vue"
import PaginationFooter from "@/components/ui/pagination/PaginationFooter.vue"
import { getAdminAuditLogsApi, type AdminAuditLog, type PageData } from "@/api/admin"
import { ADMIN_PAGE_SIZE_DEFAULT, ADMIN_PAGE_SIZE_OPTIONS, formatDate } from "@/utils/adminFormat"
import { errorMessage } from "@/utils/errorText"

const props = defineProps<{ refreshToken?: number }>()

const data = ref<PageData<AdminAuditLog>>({ items: [], total: 0, page: 1, page_size: ADMIN_PAGE_SIZE_DEFAULT })
const loading = ref(false)
const error = ref("")
const keyword = ref("")
const targetType = ref("")
const pageSize = ref(ADMIN_PAGE_SIZE_DEFAULT)
const detail = ref<AdminAuditLog | null>(null)

const targetTypeOptions = [
  { label: "全部对象", value: "" },
  { label: "用户", value: "user" },
  { label: "点数", value: "points" },
  { label: "点数规则", value: "point_rule" },
  { label: "兑换码", value: "redeem_code" },
  { label: "模型定价", value: "ai_model" },
  { label: "系统设置", value: "settings" },
  { label: "公告", value: "announcement" },
  { label: "意见反馈", value: "feedback" },
  { label: "模板", value: "template" },
  { label: "运维清扫", value: "maintenance" },
]

let loadSeq = 0

async function load(page = 1) {
  const seq = ++loadSeq
  loading.value = true
  error.value = ""
  try {
    const res = await getAdminAuditLogsApi({
      page,
      page_size: pageSize.value,
      keyword: keyword.value.trim() || undefined,
      target_type: targetType.value || undefined,
    })
    if (seq !== loadSeq) return
    data.value = res
  } catch (err: unknown) {
    if (seq !== loadSeq) return
    error.value = errorMessage(err, "操作审计加载失败")
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

function changePageSize(value: number) {
  pageSize.value = value
  load(1)
}

function formatJson(value: unknown): string {
  if (value === null || value === undefined) return "—"
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

onMounted(() => load())

watch(
  () => props.refreshToken,
  (value, prev) => {
    if (value !== undefined && value !== prev) load(data.value.page || 1)
  },
)
</script>

<template>
  <div>
    <div v-if="error" class="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{{ error }}</div>

    <div class="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
      <div class="relative w-full sm:w-72">
        <Search class="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
        <input
          v-model="keyword"
          class="h-10 w-full rounded-lg border border-zinc-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-zinc-400"
          placeholder="搜索操作人、摘要或目标 ID"
          @keyup.enter="load(1)"
        />
      </div>
      <div class="w-full sm:w-36">
        <Select v-model="targetType" :options="targetTypeOptions" placeholder="全部对象" class="h-10 w-full rounded-lg" @change="load(1)" />
      </div>
      <Button class="w-full sm:w-auto" @click="load(1)">查询</Button>
    </div>

    <div class="overflow-hidden rounded-xl border border-zinc-200 bg-white">
      <div v-if="loading" class="flex h-64 items-center justify-center text-sm text-zinc-400">
        <RefreshCw class="mr-2 h-4 w-4 animate-spin" />正在加载
      </div>
      <div v-else class="overflow-x-auto">
        <table class="w-full min-w-[920px] text-left text-sm">
          <thead>
            <tr class="border-b bg-zinc-50 text-xs text-zinc-500">
              <th class="px-4 py-3 font-medium">时间</th>
              <th class="px-4 py-3 font-medium">操作人</th>
              <th class="px-4 py-3 font-medium">动作</th>
              <th class="px-4 py-3 font-medium">目标</th>
              <th class="px-4 py-3 font-medium">摘要</th>
              <th class="px-4 py-3 text-right font-medium">详情</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in data.items" :key="item.id" class="border-b border-zinc-100 last:border-0 hover:bg-wb-hover">
              <td class="px-4 py-3.5 whitespace-nowrap text-zinc-500">{{ formatDate(item.create_time) }}</td>
              <td class="px-4 py-3.5 whitespace-nowrap font-medium text-zinc-800">{{ item.admin_username || `#${item.admin_id}` }}</td>
              <td class="px-4 py-3.5 whitespace-nowrap">
                <span class="rounded-md bg-zinc-100 px-2 py-0.5 text-xs font-medium text-zinc-700">{{ item.action_label }}</span>
              </td>
              <td class="px-4 py-3.5 whitespace-nowrap text-zinc-600">
                <span>{{ item.target_type_label }}</span>
                <span v-if="item.target_id" class="ml-1 font-mono text-xs text-zinc-400">#{{ item.target_id }}</span>
              </td>
              <td class="max-w-[340px] truncate px-4 py-3.5 text-zinc-700" :title="item.summary">{{ item.summary }}</td>
              <td class="px-4 py-3.5 text-right whitespace-nowrap">
                <button
                  v-if="item.before_data || item.after_data"
                  type="button"
                  class="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 transition hover:bg-wb-hover hover:text-zinc-900"
                  @click="detail = item"
                >
                  <Eye class="h-3.5 w-3.5" />快照
                </button>
                <span v-else class="text-xs text-zinc-300">—</span>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="!data.items.length" class="flex h-56 items-center justify-center text-sm text-zinc-400">暂无审计记录</div>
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
      title="操作审计快照"
      :description="detail ? `${detail.action_label} · ${detail.admin_username || '#' + detail.admin_id} · ${formatDate(detail.create_time)}` : ''"
      max-width-class="max-w-3xl"
      body-class="px-5 py-4 overflow-y-auto"
      @update:open="detail = null"
    >
      <template v-if="detail">
        <p class="text-sm font-medium text-zinc-900">{{ detail.summary }}</p>
        <p class="mt-1 text-xs text-zinc-500">
          动作代码：<code class="rounded bg-zinc-100 px-1.5 py-0.5 text-zinc-700">{{ detail.action }}</code>
          <span v-if="detail.target_id" class="ml-3">目标：<code class="rounded bg-zinc-100 px-1.5 py-0.5 text-zinc-700">{{ detail.target_type }}:{{ detail.target_id }}</code></span>
        </p>

        <div class="mt-4 grid gap-4 md:grid-cols-2">
          <div class="min-w-0 rounded-lg border border-zinc-200 bg-zinc-50/70 p-3">
            <p class="text-xs font-medium text-zinc-500">变更前（Before）</p>
            <pre class="mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-all font-mono text-xs leading-relaxed text-zinc-700">{{ formatJson(detail.before_data) }}</pre>
          </div>
          <div class="min-w-0 rounded-lg border border-zinc-200 bg-zinc-50/70 p-3">
            <p class="text-xs font-medium text-zinc-500">变更后（After）</p>
            <pre class="mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-all font-mono text-xs leading-relaxed text-zinc-700">{{ formatJson(detail.after_data) }}</pre>
          </div>
        </div>
      </template>
    </AppDialog>
  </div>
</template>
