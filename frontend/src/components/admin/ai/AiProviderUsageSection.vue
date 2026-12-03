<script setup lang="ts">
import { computed } from "vue"
import FieldTip from "@/components/ui/tooltip/FieldTip.vue"
import type { AdminCatalogProvider, AdminPlanUsage } from "@/api/admin"
import type { ProviderPlan } from "./providerDraft"

interface AccessKeySpec {
  vendor: "volcengine" | "alibaba" | "tencent"
  plan: string
  idLabel: string
  secretLabel: string
  idExample: string
  hint: string
}

const ACCESS_KEY_SPECS: Record<AccessKeySpec["vendor"], Omit<AccessKeySpec, "vendor" | "plan">> = {
  volcengine: {
    idLabel: "AccessKey ID",
    secretLabel: "Secret Access Key",
    idExample: "AKLT…",
    hint: "火山引擎控制台 → API 访问密钥；只用于读 Coding/Agent Plan 的用量，不随推理请求发送",
  },
  alibaba: {
    idLabel: "AccessKey ID",
    secretLabel: "AccessKey Secret",
    idExample: "LTAI…",
    hint: "阿里云控制台 → AccessKey（RAM 子账号可用）；只用于读 Token Plan 的用量，不随推理请求发送",
  },
  tencent: {
    idLabel: "SecretId",
    secretLabel: "SecretKey",
    idExample: "AKID…",
    hint: "腾讯云控制台 → 访问管理 → API 密钥；只用于读 Token Plan 企业版的用量，不随推理请求发送",
  },
}

/** 与 ai-service 的 detectPlan 同口径，新建卡未保存前也能提示对应云账号字段。 */
function detectPlanVendor(url: string): AccessKeySpec["vendor"] | null {
  const value = (url || "").trim().toLowerCase()
  if (!value) return null
  let parsed: URL
  try {
    parsed = new URL(value)
  } catch {
    return null
  }
  const host = parsed.hostname
  const path = `${parsed.pathname.replace(/\/+$/, "")}/`
  if (host.startsWith("ark.") && host.endsWith(".volces.com")) return "volcengine"
  if (/token-plan\.[a-z0-9-]+\.maas\.aliyuncs\.com/.test(host)) return "alibaba"
  if (host.endsWith("tencentmaas.com") && path.startsWith("/plan/")) return "tencent"
  return null
}

const props = defineProps<{
  provider: AdminCatalogProvider | null
  baseUrl: string
  activePlan: ProviderPlan | null
  planUsage?: AdminPlanUsage | null
  planLoading?: boolean
}>()

const accessKeyId = defineModel<string>("accessKeyId", { required: true })
const secretAccessKey = defineModel<string>("secretAccessKey", { required: true })

const accessKeySpec = computed<AccessKeySpec | null>(() => {
  const vendor = props.provider?.plan_vendor ?? detectPlanVendor(props.baseUrl)
  if (!vendor) return null
  const label = props.activePlan?.label || props.provider?.plan_label || ""
  return { vendor, plan: label, ...ACCESS_KEY_SPECS[vendor] }
})

const accessKeyHint = computed(() => {
  const spec = accessKeySpec.value
  if (!spec) return ""
  if (spec.vendor === "volcengine" && props.activePlan?.key === "payg") {
    return "按量付费用不上这对密钥；切到 Coding Plan / Agent Plan 才用它读套餐额度。它不参与推理，只是账号级只读凭证"
  }
  return spec.hint
})

const accessKeyTitle = computed(() => {
  const plan = accessKeySpec.value?.plan ?? ""
  return plan && plan !== "按量付费" ? `${plan} 用量` : "云账号密钥"
})
</script>

<template>
  <div v-if="accessKeySpec" class="grid grid-cols-[56px_minmax(0,1fr)] items-start gap-3">
    <p class="pt-2 text-xs font-medium text-zinc-500">用量</p>
    <div class="min-w-0 space-y-2 rounded-lg border border-zinc-200 bg-zinc-50/50 p-3">
      <p class="flex items-center gap-1.5 text-xs font-medium text-zinc-600">
        {{ accessKeyTitle }}
        <FieldTip :text="accessKeyHint" />
      </p>
      <div class="grid gap-2 sm:grid-cols-2">
        <label class="block space-y-1">
          <span class="text-xs text-zinc-500">{{ accessKeySpec.idLabel }}</span>
          <input
            v-model="accessKeyId"
            class="block h-9 w-full rounded-lg border border-zinc-200 bg-white px-2.5 text-xs outline-none transition-colors focus:border-zinc-900"
            :placeholder="provider?.has_access_key ? '已保存，留空保持不变' : accessKeySpec.idExample"
          />
        </label>
        <label class="block space-y-1">
          <span class="text-xs text-zinc-500">{{ accessKeySpec.secretLabel }}</span>
          <input
            v-model="secretAccessKey"
            type="password"
            autocomplete="off"
            class="block h-9 w-full rounded-lg border border-zinc-200 bg-white px-2.5 text-xs outline-none transition-colors focus:border-zinc-900"
            :placeholder="provider?.has_access_key ? '已保存，留空保持不变' : '粘贴后不回显'"
          />
        </label>
      </div>

      <p v-if="!provider" class="text-xs text-zinc-400">{{ activePlan?.key === "payg" ? "按量付费不需要填写" : "保存后会用这对密钥读一次用量" }}</p>
      <p v-else-if="planLoading" class="text-xs text-zinc-400">套餐用量查询中…</p>
      <div v-else-if="planUsage" class="space-y-2">
        <p v-if="planUsage.needs_access_key" class="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-700">
          {{ planUsage.plan }}（{{ planUsage.region }}）的用量需要上面这对密钥，填好保存即可查看
        </p>
        <p v-else-if="planUsage.error" class="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs text-red-700">{{ planUsage.error }}</p>
        <div v-else class="space-y-2">
          <div v-for="(entry, idx) in planUsage.plans" :key="entry.name ?? idx" class="space-y-1">
            <p class="text-xs font-medium text-zinc-700">
              {{ planUsage.plan }}<span v-if="entry.name && planUsage.plans.length > 1" class="text-zinc-400"> · {{ entry.name }}</span>
              <span v-if="entry.status_note" class="ml-1 rounded border border-amber-200 bg-amber-50 px-1 py-0.5 text-xs text-amber-700">{{ entry.status_note }}</span>
            </p>
            <p v-if="entry.error" class="text-xs text-red-600">{{ entry.error }}</p>
            <div v-for="win in entry.windows" :key="win.name" class="space-y-1">
              <div class="flex items-center justify-between gap-2 text-xs text-zinc-600">
                <span>{{ win.name }} 已用 <span class="font-semibold text-zinc-900">{{ win.used_percent.toFixed(0) }}%</span><span v-if="win.amount != null && win.limit != null">（{{ win.amount.toLocaleString() }} / {{ win.limit.toLocaleString() }} {{ win.unit }}）</span></span>
                <span class="text-zinc-400">{{ win.resets_at ? new Date(win.resets_at).toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "" }}</span>
              </div>
              <div class="h-1.5 w-full overflow-hidden rounded-full bg-zinc-200">
                <div class="h-full rounded-full" :class="win.used_percent > 90 ? 'bg-red-500' : win.used_percent > 70 ? 'bg-amber-500' : 'bg-emerald-500'" :style="`width: ${Math.max(0, Math.min(100, win.used_percent))}%`"></div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
