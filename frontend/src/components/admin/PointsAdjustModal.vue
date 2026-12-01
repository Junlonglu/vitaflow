<script setup lang="ts">
import { ref, watch } from "vue"
import { AlertTriangle, Coins, Gift, X } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"

const props = defineProps<{
  open: boolean
  mode: "single" | "all"
  username?: string
  submitting?: boolean
  userCount?: number
}>()

const emit = defineEmits<{
  close: []
  confirm: [points: number, description: string]
}>()

const points = ref<string>("")
const description = ref("")
const formError = ref("")
const confirmingAll = ref(false)

watch(
  () => [props.open, props.mode],
  () => {
    if (props.open) {
      points.value = ""
      description.value = props.mode === "all" ? "运营活动赠送 Flow Points" : "管理员调整 Flow Points"
      formError.value = ""
      confirmingAll.value = false
    }
  },
  { immediate: true },
)

watch([points, description], () => {
  formError.value = ""
  confirmingAll.value = false
})

function parsedPoints(): number | null {
  const raw = String(points.value ?? "").trim()
  if (!raw) return null
  const value = Number(raw)
  return Number.isFinite(value) ? value : null
}

function handleClose() {
  if (props.submitting) return
  emit("close")
}

function handleSubmit() {
  if (props.submitting) return
  const p = parsedPoints()
  if (p === null || p === 0) {
    formError.value = props.mode === "all" ? "请输入大于 0 的发放点数" : "请输入非 0 的调整点数（正数增加，负数扣减）"
    return
  }
  if (props.mode === "all" && p < 0) {
    formError.value = "全员发放点数必须大于 0"
    return
  }
  const desc = description.value.trim() || (props.mode === "all" ? "运营活动赠送 Flow Points" : "管理员调整 Flow Points")
  if (props.mode === "all" && !confirmingAll.value) {
    confirmingAll.value = true
    return
  }
  formError.value = ""
  emit("confirm", p, desc)
}
</script>

<template>
  <AppDialog
    :open="open"
    :show-close="false"
    :overlay-close="false"
    max-width-class="max-w-md"
    header-class="border-b border-zinc-100 bg-zinc-50/70 px-6 py-5"
    body-class="p-0"
    @update:open="(value) => !value && handleClose()"
  >
    <template #header>
      <div class="flex items-center justify-between gap-4">
        <div class="flex items-center gap-3">
          <span class="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-zinc-900 text-white">
            <Gift v-if="mode === 'all'" class="h-5 w-5" />
            <Coins v-else class="h-5 w-5" />
          </span>
          <div>
            <h2 class="text-lg font-semibold tracking-tight text-zinc-950">
              {{ mode === 'all' ? '全员发放 Flow Points' : `调整 Flow Points` }}
            </h2>
            <p class="mt-0.5 text-xs text-zinc-500">
              {{ mode === 'all' ? '给所有正常用户分批发放同等点数' : `为 ${username} 调整点数` }}
            </p>
          </div>
        </div>
        <button :disabled="submitting" class="shrink-0 rounded-full p-2 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700 disabled:opacity-50" aria-label="关闭" @click="handleClose">
          <X class="h-5 w-5" />
        </button>
      </div>
    </template>

    <form @submit.prevent="handleSubmit" class="space-y-5 px-6 py-6">
      <div v-if="formError" class="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
        {{ formError }}
      </div>

      <div>
        <label class="block text-sm font-semibold text-zinc-900">
          {{ mode === 'all' ? '发放额度 (点数)' : '调整额度 (正数增加，负数扣减)' }}
        </label>
        <div class="mt-2 relative">
          <input
            v-model="points"
            type="number"
            required
            step="0.01"
            :min="mode === 'all' ? 0.01 : undefined"
            :disabled="submitting"
            class="h-11 w-full rounded-lg border border-zinc-200 bg-white px-4 text-sm text-zinc-900 transition placeholder:text-zinc-400 focus:border-zinc-500 focus:outline-none focus:ring-1 focus:ring-zinc-500 disabled:bg-zinc-50"
            :placeholder="mode === 'all' ? '请输入本次发放点数（例如 50）' : '正数增加，负数扣减（例如 100 或 -50）'"
          />
        </div>
      </div>

      <div>
        <label class="block text-sm font-semibold text-zinc-900">
          {{ mode === 'all' ? '发放说明' : '调整原因' }}
        </label>
        <div class="mt-2">
          <input
            v-model="description"
            type="text"
            required
            :disabled="submitting"
            class="h-11 w-full rounded-lg border border-zinc-200 bg-white px-4 text-sm text-zinc-900 transition placeholder:text-zinc-400 focus:border-zinc-500 focus:outline-none focus:ring-1 focus:ring-zinc-500 disabled:bg-zinc-50"
            placeholder="请输入备注说明"
          />
        </div>
      </div>

      <div v-if="mode === 'all' && confirmingAll" class="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-5 text-amber-800">
        <p class="flex items-center gap-1.5 font-semibold text-amber-900">
          <AlertTriangle class="h-4 w-4 shrink-0 text-amber-600" />
          请二次确认全员发放
        </p>
        <p class="mt-1">
          即将向<template v-if="userCount">约 {{ userCount }} 位</template>所有正常状态用户每人发放
          <strong class="font-semibold">{{ parsedPoints() }}</strong> 点（说明：{{ description.trim() || "运营活动赠送 Flow Points" }}）。
          如提交超时可直接重试，系统会按同一幂等批次防重复入账。
        </p>
      </div>

      <footer class="flex items-center justify-end gap-3 pt-1">
        <Button v-if="mode === 'all' && confirmingAll" type="button" variant="outline" class="h-10 px-4" :disabled="submitting" @click="confirmingAll = false">返回修改</Button>
        <Button v-else type="button" variant="outline" class="h-10 px-5" :disabled="submitting" @click="handleClose">取消</Button>
        <Button type="submit" class="h-10 px-5" :disabled="submitting">
          {{ submitting ? "提交中..." : mode === "all" ? (confirmingAll ? "确认全员发放" : "下一步确认") : "保存" }}
        </Button>
      </footer>
    </form>
  </AppDialog>
</template>
