<script setup lang="ts">
import { ref } from "vue"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"
import Select from "@/components/ui/select/Select.vue"
import AdminListCard from "@/components/admin/AdminListCard.vue"
import { getAdminExportsApi, type AdminExport } from "@/api/admin"
import { useAdminPagedList } from "@/composables/useAdminPagedList"
import { formatDate, statusClass, statusText } from "@/utils/adminFormat"

const props = defineProps<{ refreshToken?: number }>()

const statusFilter = ref("")
const errorDetail = ref<AdminExport | null>(null)

const statusOptions = [
  { label: "全部状态", value: "" },
  { label: "成功", value: "success" },
  { label: "失败", value: "failed" },
  { label: "处理中", value: "pending" },
]

const { data, loading, error, pageSize, load, changePageSize } = useAdminPagedList<AdminExport>({
  fetchPage: (page, page_size) => getAdminExportsApi({ page, page_size, status: statusFilter.value || undefined }),
  errorFallback: "导出记录加载失败",
  refreshToken: () => props.refreshToken,
})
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
        <div class="w-full sm:w-32">
          <Select v-model="statusFilter" :options="statusOptions" placeholder="全部状态" class="h-10 w-full rounded-lg" @change="load(1)" />
        </div>
      </div>
    </template>

    <table class="w-full min-w-[920px] text-left text-sm">
      <thead>
        <tr class="border-b bg-zinc-50 text-xs text-zinc-500">
          <th class="px-5 py-3">文件</th>
          <th class="px-5 py-3">用户</th>
          <th class="px-5 py-3">格式</th>
          <th class="px-5 py-3">简历 ID</th>
          <th class="px-5 py-3">状态</th>
          <th class="px-5 py-3">错误原因</th>
          <th class="px-5 py-3">时间</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in data.items" :key="item.id" class="border-b border-zinc-100 last:border-0">
          <td class="max-w-64 truncate px-5 py-4 font-medium" :title="item.file_name">{{ item.file_name }}</td>
          <td class="px-5 py-4">{{ item.username }}</td>
          <td class="px-5 py-4 uppercase">{{ item.file_type }}</td>
          <td class="px-5 py-4">{{ item.resume_id }}</td>
          <td class="px-5 py-4"><span class="rounded-full px-2 py-1 text-xs ring-1 ring-inset" :class="statusClass(item.status)">{{ statusText(item.status) }}</span></td>
          <td class="max-w-[260px] px-5 py-4">
            <button
              v-if="item.error_message"
              type="button"
              class="block max-w-full truncate text-left text-xs text-red-600 hover:underline"
              :title="item.error_message"
              @click="errorDetail = item"
            >
              {{ item.error_message }}
            </button>
            <span v-else class="text-xs text-zinc-300">—</span>
          </td>
          <td class="px-5 py-4 text-zinc-500 whitespace-nowrap">{{ formatDate(item.create_time) }}</td>
        </tr>
      </tbody>
    </table>

    <template #dialogs>
      <AppDialog
        :open="!!errorDetail"
        title="导出失败详情"
        :description="errorDetail ? `${errorDetail.file_name} · ${errorDetail.username} · ${formatDate(errorDetail.create_time)}` : ''"
        max-width-class="max-w-xl"
        body-class="px-5 py-4 overflow-y-auto"
        @update:open="errorDetail = null"
      >
        <pre v-if="errorDetail" class="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-red-50 p-3.5 text-xs leading-relaxed text-red-700">{{ errorDetail.error_message }}</pre>
      </AppDialog>
    </template>
  </AdminListCard>
</template>
