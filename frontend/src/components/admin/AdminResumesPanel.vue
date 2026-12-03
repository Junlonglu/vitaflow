<script setup lang="ts">
import { ref } from "vue"
import { Search } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import AdminListCard from "@/components/admin/AdminListCard.vue"
import {
  getAdminResumesApi,
  getAdminTemplatesApi,
  type AdminResume,
  type AdminTemplate,
} from "@/api/admin"
import { useAdminPagedList } from "@/composables/useAdminPagedList"
import { formatDate } from "@/utils/adminFormat"

const props = defineProps<{ refreshToken?: number }>()

const keyword = ref("")
const templates = ref<AdminTemplate[]>([])
const languageLabel: Record<string, string> = { "zh-CN": "简体中文", en: "英文" }

let templatesLoaded = false

async function ensureTemplates() {
  if (templatesLoaded) return
  templatesLoaded = true
  try {
    templates.value = (await getAdminTemplatesApi({ page: 1, page_size: 100 })).items
  } catch {
    templates.value = []
  }
}

function templateName(templateId?: string) {
  if (!templateId) return "未设置"
  return templates.value.find((item) => item.template_id === templateId)?.name || templateId
}

const { data, loading, error, pageSize, load, changePageSize } = useAdminPagedList<AdminResume>({
  fetchPage: async (page, page_size) => {
    await ensureTemplates()
    return getAdminResumesApi({ page, page_size, keyword: keyword.value })
  },
  errorFallback: "简历列表加载失败",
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
  >
    <template #filters>
      <div class="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <div class="relative w-full sm:w-72">
          <Search class="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
          <input
            v-model="keyword"
            class="h-10 w-full rounded-lg border border-zinc-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-zinc-400"
            placeholder="搜索用户名、邮箱或标题"
            @keyup.enter="load(1)"
          />
        </div>
        <Button class="w-full sm:w-auto" @click="load(1)">查询</Button>
      </div>
    </template>

    <table class="w-full min-w-[800px] text-left text-sm">
      <thead>
        <tr class="border-b bg-zinc-50 text-xs text-zinc-500">
          <th class="px-5 py-3">简历</th>
          <th class="px-5 py-3">所属用户</th>
          <th class="px-5 py-3">模板</th>
          <th class="px-5 py-3">语言</th>
          <th class="px-5 py-3">更新时间</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in data.items" :key="item.id" class="border-b border-zinc-100 last:border-0">
          <td class="px-5 py-4"><p class="font-medium">{{ item.title }}</p><p class="text-xs text-zinc-400">#{{ item.id }}</p></td>
          <td class="px-5 py-4"><p>{{ item.username }}</p><p class="text-xs text-zinc-400">{{ item.email }}</p></td>
          <td class="px-5 py-4"><p class="font-medium text-zinc-900">{{ templateName(item.template_id) }}</p><p class="mt-0.5 text-xs text-zinc-400">{{ item.template_id }}</p></td>
          <td class="px-5 py-4">{{ languageLabel[item.language] || item.language }}</td>
          <td class="px-5 py-4 text-zinc-500">{{ formatDate(item.update_time) }}</td>
        </tr>
      </tbody>
    </table>
  </AdminListCard>
</template>
