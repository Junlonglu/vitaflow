<script setup lang="ts">
import { RefreshCw } from "lucide-vue-next"
import PaginationFooter from "@/components/ui/pagination/PaginationFooter.vue"
import { ADMIN_PAGE_SIZE_OPTIONS } from "@/utils/adminFormat"

withDefaults(
  defineProps<{
    loading: boolean
    error?: string
    empty: boolean
    emptyText?: string
    page: number
    total: number
    pageSize: number
    pageSizeOptions?: Array<{ label: string; value: number }>
  }>(),
  {
    error: "",
    emptyText: "暂无数据",
    pageSizeOptions: () => [...ADMIN_PAGE_SIZE_OPTIONS],
  },
)

const emit = defineEmits<{
  (e: "update:page", page: number): void
  (e: "update:pageSize", pageSize: number): void
  (e: "change", page: number): void
}>()
</script>

<template>
  <div>
    <div v-if="error" class="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{{ error }}</div>

    <slot name="filters" />

    <div class="overflow-hidden rounded-xl border border-zinc-200 bg-white">
      <div v-if="loading" class="flex h-64 items-center justify-center text-sm text-zinc-400">
        <RefreshCw class="mr-2 h-4 w-4 animate-spin" />正在加载
      </div>
      <div v-else class="overflow-x-auto">
        <slot />
        <slot v-if="empty" name="empty">
          <div class="flex h-56 items-center justify-center text-sm text-zinc-400">{{ emptyText }}</div>
        </slot>
      </div>

      <PaginationFooter
        v-if="total"
        :page="page"
        :total="total"
        :page-size="pageSize"
        :page-size-options="pageSizeOptions"
        @update:page="emit('update:page', $event)"
        @update:page-size="emit('update:pageSize', $event)"
        @change="emit('change', $event)"
      />
    </div>

    <slot name="dialogs" />
  </div>
</template>
