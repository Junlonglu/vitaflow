<script setup lang="ts">
/**
 * 顶部常驻 KPI 条：全部是窗口值 + 环比，不随 tab 切换。
 *
 * 累计值（用户总数、上线天数）刻意不放这里——它们是单调递增的，做不了决策，
 * 只在面板标题右侧当脚注。
 */
import { computed } from "vue"
import { ArrowUpRight } from "lucide-vue-next"
import type { DashboardData } from "@/api/admin"
import { deltaToneClass, formatCurrency, formatDeltaPct, formatNumber } from "@/utils/adminFormat"

const props = defineProps<{
  kpi: DashboardData["kpi"]
  days: number
  range?: string
}>()

const emit = defineEmits<{
  navigate: [payload: { section: string; query?: Record<string, string | undefined> }]
}>()

interface KpiCard {
  key: string
  label: string
  raw: DashboardData["kpi"]["ai_calls"]
  text: string
  target: { section: string; query?: Record<string, string | undefined> }
  /** 越少越好的指标（失败数），涨了显示红色 */
  inverted?: boolean
  span?: boolean
}

const cards = computed<KpiCard[]>(() => [
  {
    key: "active_users",
    label: "活跃用户",
    raw: props.kpi.active_users,
    text: formatNumber(props.kpi.active_users.value),
    target: { section: "users" },
  },
  {
    key: "ai_calls",
    label: "AI 调用",
    raw: props.kpi.ai_calls,
    text: formatNumber(props.kpi.ai_calls.value),
    target: { section: "ai", query: { view: "all", range: props.range || "7d" } },
  },
  {
    key: "resumes",
    label: "新建简历",
    raw: props.kpi.resumes,
    text: formatNumber(props.kpi.resumes.value),
    target: { section: "resumes" },
  },
  {
    key: "revenue",
    label: "兑换收入",
    raw: props.kpi.revenue_cny,
    text: formatCurrency(props.kpi.revenue_cny.value),
    target: { section: "redeem-codes" },
  },
  {
    key: "failed_calls",
    label: "失败调用",
    raw: props.kpi.failed_calls,
    text: formatNumber(props.kpi.failed_calls.value),
    target: { section: "ai", query: { view: "failed", range: props.range || "7d" } },
    inverted: true,
    span: true,
  },
])
</script>

<template>
  <section class="@container">
    <div class="grid grid-cols-2 gap-3 @3xl:grid-cols-5">
      <button
        v-for="card in cards"
        :key="card.key"
        type="button"
        class="group flex min-w-0 flex-col rounded-xl border border-zinc-200 bg-white p-3.5 text-left transition hover:border-zinc-300 hover:bg-wb-hover sm:p-4"
        :class="card.span ? 'col-span-2 @3xl:col-span-1' : ''"
        @click="emit('navigate', card.target)"
      >
        <div class="flex items-center justify-between gap-1">
          <p class="truncate text-[13px] text-zinc-500" :title="card.label">{{ card.label }}</p>
          <ArrowUpRight class="h-3.5 w-3.5 shrink-0 text-zinc-300 transition group-hover:text-zinc-600" />
        </div>
        <p
          class="mt-1.5 truncate text-[20px] font-semibold tracking-tight tabular-nums"
          :class="card.inverted && card.raw.value > 0 ? 'text-red-600' : 'text-zinc-900'"
          :title="card.text"
        >
          {{ card.text }}
        </p>
        <p class="mt-1 flex items-center gap-1 text-xs whitespace-nowrap">
          <span class="tabular-nums" :class="deltaToneClass(card.raw.delta_pct, card.inverted)">{{ formatDeltaPct(card.raw.delta_pct) }}</span>
          <span class="text-zinc-400">较前 {{ days }} 天</span>
        </p>
      </button>
    </div>
  </section>
</template>
