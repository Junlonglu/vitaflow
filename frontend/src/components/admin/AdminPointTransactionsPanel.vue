<script setup lang="ts">
import { ref } from "vue"
import { Search } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import Select from "@/components/ui/select/Select.vue"
import ConfirmDialog from "@/components/ui/dialog/ConfirmDialog.vue"
import AdminListCard from "@/components/admin/AdminListCard.vue"
import {
  getAdminFlowPointTransactionsApi,
  revokeAllUsersFlowPointsGrantApi,
  type AdminFlowPointTransaction,
} from "@/api/admin"
import { formatDate, formatTokenNumber, modelDisplay } from "@/utils/adminFormat"
import { useAdminModelFilter } from "@/composables/useAdminModelFilter"
import { useAdminPagedList } from "@/composables/useAdminPagedList"
import { errorMessage } from "@/utils/errorText"
import { showGlobalToast } from "@/utils/toast"

const props = defineProps<{ refreshToken?: number; initialQuery?: Record<string, string> }>()

const keyword = ref(props.initialQuery?.keyword || "")
const userIdFilter = ref<number | undefined>(
  props.initialQuery?.user_id && /^\d+$/.test(props.initialQuery.user_id) ? Number(props.initialQuery.user_id) : undefined,
)
const direction = ref("")
const featureType = ref("")
const modelFilter = ref("")

const directionOptions = [
  { label: "全部方向", value: "" },
  { label: "扣减", value: "consume" },
  { label: "充值发放", value: "recharge" },
]

const featureOptions = [
  { label: "全部功能", value: "" },
  { label: "AI 智能生成", value: "generate_resume" },
  { label: "导入简历", value: "import_resume" },
  { label: "AI 润色", value: "section_optimize" },
  { label: "AI 助手", value: "ai_chat" },
  { label: "智能诊断", value: "resume_score" },
  { label: "JD 优化", value: "jd_optimize" },
  { label: "简历翻译", value: "resume_translate" },
  { label: "兑换码充值", value: "redeem" },
  { label: "管理员调整", value: "admin_adjust" },
  { label: "全员发放", value: "admin_grant_all" },
  { label: "全员发放撤回", value: "admin_grant_all_revoke" },
  { label: "注册赠送", value: "signup_gift" },
]

const { options: modelOptions, ensureLoaded: ensureModels } = useAdminModelFilter()

const { data, loading, error, pageSize, load, changePageSize } = useAdminPagedList<AdminFlowPointTransaction>({
  fetchPage: (page, page_size) =>
    getAdminFlowPointTransactionsApi({
      page,
      page_size,
      keyword: keyword.value,
      direction: direction.value || undefined,
      feature_type: featureType.value || undefined,
      model: modelFilter.value || undefined,
      user_id: userIdFilter.value,
    }),
  errorFallback: "点数流水加载失败",
  refreshToken: () => props.refreshToken,
  beforeFirstLoad: ensureModels,
})

const showRevokeConfirm = ref(false)
const revokeTarget = ref<AdminFlowPointTransaction | null>(null)

function requestRevoke(item: AdminFlowPointTransaction) {
  if (!item.grant_batch_no) return
  revokeTarget.value = item
  showRevokeConfirm.value = true
}

async function executeRevoke() {
  const batchNo = revokeTarget.value?.grant_batch_no
  if (!batchNo) return
  try {
    const result = await revokeAllUsersFlowPointsGrantApi(batchNo, {
      description: `撤回误发放批次 ${batchNo}`,
    })
    showGlobalToast(`已分 ${result.batches} 批撤回 ${result.count} 个用户的发放`)
    await load(data.value.page || 1)
  } catch (err: unknown) {
    showGlobalToast(errorMessage(err, "撤回发放失败"), "error")
  } finally {
    showRevokeConfirm.value = false
    revokeTarget.value = null
  }
}
</script>

<template>
  <AdminListCard
    :loading="loading"
    :error="error"
    :empty="!data.items.length"
    :page="data.page"
    :total="data.total"
    :page-size="pageSize"
    @update:page="load($event)"
    @update:page-size="changePageSize"
    @change="load"
  >
    <template #filters>
      <div class="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <div class="relative w-full sm:w-72">
          <Search class="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
          <input
            v-model="keyword"
            class="h-10 w-full rounded-lg border border-zinc-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-zinc-400"
            placeholder="搜索用户、邮箱或说明"
            @keyup.enter="load(1)"
          />
        </div>
        <div class="w-full sm:w-32">
          <Select v-model="direction" :options="directionOptions" placeholder="全部方向" class="h-10 w-full rounded-lg" @change="load(1)" />
        </div>
        <div class="w-full sm:w-40">
          <Select v-model="featureType" :options="featureOptions" placeholder="全部功能" class="h-10 w-full rounded-lg" @change="load(1)" />
        </div>
        <div class="w-full sm:w-44">
          <Select v-model="modelFilter" :options="modelOptions" placeholder="全部模型" class="h-10 w-full rounded-lg" @change="load(1)" />
        </div>
        <Button class="w-full sm:w-auto" @click="load(1)">查询</Button>
        <button
          v-if="userIdFilter"
          type="button"
          class="inline-flex h-10 items-center gap-1.5 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-xs font-medium text-zinc-700 hover:bg-zinc-100"
          @click="userIdFilter = undefined; load(1)"
        >
          用户 #{{ userIdFilter }}
          <span class="text-zinc-400">×</span>
        </button>
      </div>
    </template>

    <table class="w-full min-w-[1240px] text-left text-sm">
      <thead>
        <tr class="border-b bg-zinc-50 text-xs text-zinc-500">
          <th class="px-5 py-3">用户</th>
          <th class="px-5 py-3">类型</th>
          <th class="px-5 py-3">模型</th>
          <th class="px-5 py-3">变动</th>
          <th class="px-5 py-3">余额</th>
          <th class="px-5 py-3">Token</th>
          <th class="px-5 py-3">说明</th>
          <th class="px-5 py-3">时间</th>
          <th class="px-5 py-3 text-right">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in data.items" :key="item.id" class="border-b border-zinc-100 last:border-0">
          <td class="px-5 py-4">
            <p class="font-medium text-zinc-900">{{ item.username }}</p>
            <p class="mt-0.5 text-xs text-zinc-400">{{ item.email }}</p>
          </td>
          <td class="px-5 py-4 whitespace-nowrap"><span class="whitespace-nowrap rounded-full bg-zinc-100 px-2.5 py-1 text-xs font-medium text-zinc-700">{{ item.feature_name }}</span></td>
          <td class="px-5 py-4 whitespace-nowrap">
            <p class="font-medium text-zinc-800">{{ modelDisplay(item).display || "—" }}</p>
            <p v-if="modelDisplay(item).raw" class="mt-0.5 text-xs text-zinc-400">{{ modelDisplay(item).raw }}</p>
          </td>
          <td class="px-5 py-4 whitespace-nowrap">
            <span class="font-semibold" :class="item.points_delta > 0 ? 'text-emerald-700' : 'text-red-600'">{{ item.points_delta > 0 ? "+" : "" }}{{ item.points_delta }}</span>
          </td>
          <td class="px-5 py-4 text-zinc-700">{{ item.balance_after }}</td>
          <td class="px-5 py-4 text-zinc-500">{{ item.tokens_used ? formatTokenNumber(item.tokens_used) : "—" }}</td>
          <td class="max-w-md truncate px-5 py-4 text-zinc-600" :title="item.description">{{ item.description || "—" }}</td>
          <td class="px-5 py-4 text-zinc-500 whitespace-nowrap">{{ formatDate(item.create_time) }}</td>
          <td class="px-5 py-4 text-right whitespace-nowrap">
            <button
              v-if="item.can_revoke"
              class="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-700 transition hover:border-red-200 hover:bg-red-50 hover:text-red-600 active:scale-95"
              @click="requestRevoke(item)"
            >
              撤回批次
            </button>
            <span v-else class="text-xs text-zinc-300">—</span>
          </td>
        </tr>
      </tbody>
    </table>

    <template #dialogs>
      <ConfirmDialog
        v-model:open="showRevokeConfirm"
        title="确认撤回全员发放？"
        :description="`将撤回批次 ${revokeTarget?.grant_batch_no || ''} 的全员发放。若用户余额不足，将扣到 0，并保留完整撤回流水。`"
        destructive
        @confirm="executeRevoke"
      />
    </template>
  </AdminListCard>
</template>
