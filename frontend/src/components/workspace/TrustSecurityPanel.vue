<script setup lang="ts">
import { History, ShieldCheck, Trash2 } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import type { UserAiAuditLog, UserAiSecurityInfo } from "@/api/userAi"

defineProps<{
  securityInfo: UserAiSecurityInfo | null
  auditLogs: UserAiAuditLog[]
  clearingKeys: boolean
  hasModels: boolean
}>()

const emit = defineEmits<{
  "request-clear": []
}>()

function formatAuditTime(value: string | null) {
  if (!value) return "—"
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "—"
  return date.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })
}

function formatAuditDetail(item: UserAiAuditLog) {
  if (item.label) return item.label
  const raw = (item.detail || "").trim()
  if (!raw) return ""
  const okMatch = raw.match(/^ok=(True|False);\s*(.*)$/i)
  if (okMatch) {
    const status = okMatch[1].toLowerCase() === "true" ? "成功" : "失败"
    return okMatch[2] ? `${status} · ${okMatch[2]}` : status
  }
  const modelMatch = raw.match(/^model=(.+)$/)
  if (modelMatch) return `模型 ${modelMatch[1]}`
  const removedMatch = raw.match(/^removed=(\d+)$/)
  if (removedMatch) return `共清除 ${removedMatch[1]} 条配置`
  const upgradedMatch = raw.match(/^upgraded=(\d+)$/)
  if (upgradedMatch) return `自动升级 ${upgradedMatch[1]} 条加密记录`
  const deletedMatch = raw.match(/^id=\d+;\s*label=(.+)$/)
  if (deletedMatch) return deletedMatch[1]
  return raw
}
</script>

<template>
  <section class="mt-4 rounded-xl border border-zinc-200 bg-white p-5 sm:p-6">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="min-w-0">
        <div class="flex flex-wrap items-center gap-2">
          <ShieldCheck class="h-4 w-4 shrink-0 text-zinc-400" />
          <h2 class="text-[15px] font-medium text-zinc-900">密钥与隐私</h2>
          <span
            v-if="securityInfo"
            class="shrink-0 rounded-md px-1.5 py-0.5 text-xs"
            :class="securityInfo.mode === 'dedicated' ? 'bg-zinc-100 text-zinc-600' : 'bg-amber-50 text-amber-700'"
          >
            {{ securityInfo.mode === "dedicated" ? `独立密钥 · ${securityInfo.active_kid}` : "兼容加密模式" }}
          </span>
        </div>
      </div>
      <Button size="sm" variant="outline" :disabled="clearingKeys || !hasModels" @click="emit('request-clear')">
        <Trash2 class="h-3.5 w-3.5" />
        清除全部密钥
      </Button>
    </div>

    <p v-if="securityInfo?.mode === 'legacy'" class="mt-3 rounded-lg border border-amber-200/60 bg-amber-50 px-3 py-2 text-[12px] leading-relaxed text-amber-700">
      当前环境处于本地兼容加密模式，你的 API Key 仍以密文保存；正式部署时建议由管理员配置独立加密密钥。
    </p>

    <dl class="mt-4 grid grid-cols-1 gap-x-6 gap-y-3 border-t border-zinc-100 pt-4 text-[12px] leading-relaxed sm:grid-cols-2">
      <div>
        <dt class="text-zinc-400">存哪里</dt>
        <dd class="mt-0.5 text-zinc-600">{{ securityInfo?.storage || "服务端数据库，Fernet 密文" }}</dd>
      </div>
      <div>
        <dt class="text-zinc-400">谁能看到</dt>
        <dd class="mt-0.5 text-zinc-600">页面只显示掩码；明文仅出现在服务端发往模型厂商的那一次请求中</dd>
      </div>
      <div>
        <dt class="text-zinc-400">如何彻底删除</dt>
        <dd class="mt-0.5 text-zinc-600">点「清除全部密钥」删除全部模型配置与密钥，不可恢复；技能不受影响</dd>
      </div>
      <div>
        <dt class="text-zinc-400">密钥轮换</dt>
        <dd class="mt-0.5 text-zinc-600">加密口令与登录密钥相互独立；部署方轮换后打开本页会自动升级历史密文</dd>
      </div>
    </dl>

    <div class="mt-4 border-t border-zinc-100 pt-4">
      <div class="flex flex-wrap items-center gap-2 text-[13px] font-medium text-zinc-700">
        <History class="h-3.5 w-3.5 text-zinc-400" />
        最近使用记录
        <span class="font-normal text-zinc-400">仅你自己可见</span>
      </div>
      <p v-if="!auditLogs.length" class="mt-2 text-[12px] text-zinc-400">暂无记录</p>
      <ul v-else class="mt-2 divide-y divide-zinc-100">
        <li v-for="item in auditLogs.slice(0, 8)" :key="item.id" class="flex items-baseline gap-3 py-2 text-[12px]">
          <span class="shrink-0 font-mono text-xs text-zinc-400">{{ formatAuditTime(item.create_time) }}</span>
          <span class="shrink-0 text-zinc-700">{{ item.action_label }}</span>
          <span class="truncate text-zinc-400">{{ formatAuditDetail(item) }}</span>
        </li>
      </ul>
    </div>
  </section>
</template>
