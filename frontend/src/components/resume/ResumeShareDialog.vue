<script setup lang="ts">
import { errorMessage } from "@/utils/errorText"
import { computed, ref, watch } from "vue"
import { Check, Clock3, Copy, ExternalLink, Link2, MessageSquareText, RefreshCw, ShieldCheck } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"
import ConfirmDialog from "@/components/ui/dialog/ConfirmDialog.vue"
import DateTimePicker from "@/components/ui/DateTimePicker.vue"
import Select from "@/components/ui/select/Select.vue"
import { getResumeShareApi, updateResumeShareApi, type ResumeShareSettings } from "@/api/resume"
import { showGlobalToast } from "@/utils/toast"

defineOptions({ inheritAttrs: false })

const props = defineProps<{
  open: boolean
  resumeId: number
  resumeTitle: string
}>()

const emit = defineEmits<{ "update:open": [value: boolean] }>()

const loading = ref(false)
const saving = ref(false)
const config = ref<ResumeShareSettings | null>(null)
const enabled = ref(false)
const expiryMode = ref("7")
const customExpireTime = ref("")
const maskSensitive = ref(false)
const copiedLink = ref(false)
const copiedText = ref(false)
const resetConfirmOpen = ref(false)
const customToken = ref("")
const savedToken = ref("")
const shareBase = `${window.location.origin}/share/`

const expiryOptions = [
  { label: "永久有效", value: "permanent" },
  { label: "1 天", value: "1" },
  { label: "7 天", value: "7" },
  { label: "30 天", value: "30" },
  { label: "90 天", value: "90" },
  { label: "自定义时间", value: "custom" },
]

const shareLink = computed(() => config.value?.token ? `${window.location.origin}/share/${config.value.token}` : "")
const shareText = computed(() => {
  const title = props.resumeTitle.trim()
  const resumeName = title && title !== "未命名简历" ? `「${title}」` : "个人简历"
  return `您好，我通过 ResumeFlow 向您分享了一份${resumeName}在线简历，期待与您进一步沟通。\n查看链接：${shareLink.value}`
})
const statusText = computed(() => {
  if (!config.value?.enabled) return "分享未开启"
  if (!config.value.active) return "分享已过期"
  if (!config.value.expire_time) return "公开链接永久有效"
  return `有效至 ${new Date(config.value.expire_time).toLocaleString("zh-CN", { hour12: false })}`
})
const submitLabel = computed(() => {
  if (saving.value) return "保存中..."
  if (enabled.value) return config.value?.enabled ? "保存设置" : "保存并开启"
  return config.value?.enabled ? "关闭分享" : "保存设置"
})

function toDatetimeLocal(value?: string | null) {
  if (!value) return ""
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 16)
  const pad = (num: number) => String(num).padStart(2, "0")
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

async function loadSettings() {
  loading.value = true
  try {
    const data = await getResumeShareApi(props.resumeId)
    config.value = data
    enabled.value = data.enabled
    maskSensitive.value = data.mask_sensitive
    customToken.value = data.token || ""
    savedToken.value = data.token || ""
    if (data.expire_time) {
      expiryMode.value = "custom"
      customExpireTime.value = toDatetimeLocal(data.expire_time)
    } else {
      expiryMode.value = data.enabled ? "permanent" : "7"
      customExpireTime.value = ""
    }
  } catch (error: unknown) {
    showGlobalToast(errorMessage(error, "分享设置加载失败"), "error")
    emit("update:open", false)
  } finally {
    loading.value = false
  }
}

function resolvedExpireTime() {
  if (!enabled.value || expiryMode.value === "permanent") return null
  if (expiryMode.value === "custom") {
    if (!customExpireTime.value) throw new Error("请选择分享过期时间")
    const date = new Date(customExpireTime.value)
    if (Number.isNaN(date.getTime())) throw new Error("分享过期时间格式无效，请重新选择")
    return date.toISOString()
  }
  const days = Number(expiryMode.value)
  const date = new Date()
  date.setDate(date.getDate() + (Number.isFinite(days) ? days : 7))
  if (Number.isNaN(date.getTime())) throw new Error("分享过期时间无效")
  return date.toISOString()
}

async function saveSettings(regenerateToken = false) {
  const wasEnabled = Boolean(config.value?.enabled)
  saving.value = true
  try {
    const nextToken = customToken.value.trim()
    const shouldUpdateToken = !regenerateToken && nextToken && nextToken !== savedToken.value
    config.value = await updateResumeShareApi(props.resumeId, {
      enabled: enabled.value,
      expire_time: resolvedExpireTime(),
      regenerate_token: regenerateToken,
      mask_sensitive: maskSensitive.value,
      custom_token: shouldUpdateToken ? nextToken : undefined,
    })
    customToken.value = config.value.token || ""
    savedToken.value = config.value.token || ""
    if (config.value.expire_time) {
      customExpireTime.value = toDatetimeLocal(config.value.expire_time)
    }
    resetConfirmOpen.value = false
    if (regenerateToken) {
      showGlobalToast("分享链接已重新生成")
    } else if (enabled.value) {
      showGlobalToast(wasEnabled ? "分享设置已保存" : "分享已开启")
    } else {
      showGlobalToast(wasEnabled ? "分享已关闭" : "分享设置已保存")
    }
  } catch (error: unknown) {
    showGlobalToast(errorMessage(error, "分享设置保存失败"), "error")
  } finally {
    saving.value = false
  }
}

async function copyLink() {
  if (!shareLink.value) return
  try {
    await navigator.clipboard.writeText(shareLink.value)
    copiedLink.value = true
    showGlobalToast("分享链接已复制")
    window.setTimeout(() => {
      copiedLink.value = false
    }, 1800)
  } catch {
    showGlobalToast("复制失败，请手动复制链接", "error")
  }
}

async function copyShareText() {
  if (!shareText.value) return
  try {
    await navigator.clipboard.writeText(shareText.value)
    copiedText.value = true
    showGlobalToast("推荐话术已复制")
    window.setTimeout(() => {
      copiedText.value = false
    }, 1800)
  } catch {
    showGlobalToast("复制失败，请稍后重试", "error")
  }
}

function openSharePage() {
  if (shareLink.value) window.open(shareLink.value, "_blank", "noopener,noreferrer")
}

watch(
  () => props.open,
  (open) => {
    if (open) loadSettings()
  },
  { immediate: true },
)
</script>

<template>
  <AppDialog
    v-bind="$attrs"
    :open="open"
    title="分享简历"
    description="只有持有有效链接的人可以查看，无法编辑。"
    max-width-class="max-w-xl"
    header-class="border-b border-zinc-100 px-4 py-4 sm:px-6 sm:py-5"
    body-class="overflow-y-auto space-y-5 p-4 sm:p-6"
    footer-class="flex shrink-0 items-center justify-end gap-3 border-t border-zinc-100 bg-zinc-50 px-4 py-3 sm:px-6 sm:py-4"
    @update:open="(value) => $emit('update:open', value)"
  >
    <template #icon>
      <span class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-zinc-900 text-white"><Link2 class="h-5 w-5" /></span>
    </template>

    <div v-if="loading" class="flex h-72 items-center justify-center">
      <RefreshCw class="h-5 w-5 animate-spin text-zinc-400" />
    </div>
    <div v-else class="space-y-5">
            <div class="flex items-center justify-between gap-4 rounded-2xl border border-zinc-200 bg-zinc-50/70 px-4 py-3.5">
              <span class="flex items-center gap-3">
                <ShieldCheck class="h-5 w-5 text-zinc-600" />
                <span><span class="block text-sm font-semibold text-zinc-900">开启公开分享</span><span class="mt-0.5 block text-xs text-zinc-500">关闭后，原链接会立即停止访问。</span></span>
              </span>
              <button
                type="button"
                role="switch"
                :aria-checked="enabled"
                aria-label="开启公开分享"
                class="relative h-7 w-12 shrink-0 rounded-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-900 focus-visible:ring-offset-2"
                :class="enabled ? 'bg-zinc-900' : 'bg-zinc-300'"
                @click="enabled = !enabled"
              >
                <span
                  class="absolute left-0 top-1 h-5 w-5 rounded-full bg-white transition-transform"
                  :class="enabled ? 'translate-x-6' : 'translate-x-1'"
                ></span>
              </button>
            </div>

            <div
              class="flex items-center justify-between gap-4 rounded-2xl border border-zinc-200 px-4 py-3.5 transition-opacity"
              :class="{ 'pointer-events-none opacity-45': !enabled }"
              :inert="!enabled"
            >
              <span class="min-w-0">
                <span class="block text-sm font-semibold text-zinc-900">敏感信息脱敏</span>
                <span class="mt-0.5 block text-xs leading-5 text-zinc-500">隐藏姓名、头像、电话、邮箱、地址等个人信息。</span>
              </span>
              <button
                type="button"
                role="switch"
                :aria-checked="maskSensitive"
                aria-label="敏感信息脱敏"
                :disabled="!enabled"
                class="relative h-7 w-12 shrink-0 rounded-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-900 focus-visible:ring-offset-2"
                :class="maskSensitive ? 'bg-zinc-900' : 'bg-zinc-300'"
                @click="enabled && (maskSensitive = !maskSensitive)"
              >
                <span
                  class="absolute left-0 top-1 h-5 w-5 rounded-full bg-white transition-transform"
                  :class="maskSensitive ? 'translate-x-6' : 'translate-x-1'"
                ></span>
              </button>
            </div>

            <div :class="{ 'pointer-events-none opacity-45': !enabled }" :inert="!enabled">
              <label class="text-sm font-medium text-zinc-700">分享有效期</label>
              <div class="mt-2 grid gap-3 sm:grid-cols-2">
                <Select
                  v-model="expiryMode"
                  :options="expiryOptions"
                  :disabled="!enabled"
                  placeholder="选择分享有效期"
                  class="!h-11 !rounded-lg border-zinc-200 focus:border-zinc-900 focus:ring-1 focus:ring-zinc-900 text-sm"
                />
                <DateTimePicker v-if="expiryMode === 'custom'" v-model="customExpireTime" placeholder="选择截至时间" />
                <div v-else class="flex h-11 items-center gap-2 rounded-lg border border-zinc-100 bg-zinc-50 px-3 text-xs text-zinc-500"><Clock3 class="h-4 w-4 shrink-0" /><span class="truncate">{{ expiryMode === "permanent" ? "链接不会自动过期" : `保存后 ${expiryMode} 天失效` }}</span></div>
              </div>
            </div>

            <div :class="{ 'pointer-events-none opacity-45': !enabled }" :inert="!enabled">
              <label class="text-sm font-medium text-zinc-700">自定义分享链接</label>
              <div class="mt-2 flex min-w-0 items-center rounded-lg border border-zinc-200 bg-white px-3 py-2.5 focus-within:border-zinc-900 focus-within:ring-1 focus-within:ring-zinc-900">
                <span class="max-w-[55%] shrink-0 truncate text-xs text-zinc-400">{{ shareBase }}</span>
                <input
                  v-model.trim="customToken"
                  :disabled="!enabled"
                  maxlength="64"
                  placeholder="your-resume"
                  class="min-w-0 flex-1 bg-transparent text-xs text-zinc-700 outline-none"
                />
              </div>
              <p class="mt-1.5 text-xs leading-5 text-zinc-500">8–64 位，字母或数字开头（太短容易被猜中）</p>
            </div>

            <div v-if="config?.token && config.enabled" class="space-y-3 rounded-2xl border border-blue-100 bg-blue-50/40 p-4">
              <div class="flex items-center justify-between gap-3">
                <span class="text-xs font-medium" :class="config.active ? 'text-emerald-700' : 'text-amber-700'">{{ statusText }}</span>
                <button type="button" class="inline-flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-zinc-900" :disabled="saving" @click="resetConfirmOpen = true"><RefreshCw class="h-3.5 w-3.5" />重置链接</button>
              </div>
              <div class="flex items-center gap-2 rounded-lg border border-blue-100 bg-white px-3 py-2.5">
                <input :value="shareLink" readonly class="min-w-0 flex-1 bg-transparent text-xs text-zinc-600 outline-none" />
                <button type="button" class="shrink-0 text-zinc-500 hover:text-zinc-900" title="仅复制链接" aria-label="复制分享链接" @click="copyLink">
                  <Check v-if="copiedLink" class="h-4 w-4 text-emerald-600" />
                  <Copy v-else class="h-4 w-4" />
                </button>
              </div>
              <div class="flex flex-wrap items-center justify-end gap-2">
                <Button variant="outline" size="sm" class="h-9 bg-white" @click="copyShareText">
                  <Check v-if="copiedText" class="h-4 w-4 shrink-0 text-emerald-600" />
                  <MessageSquareText v-else class="h-4 w-4 shrink-0" />
                  {{ copiedText ? "已复制话术" : "复制推荐话术" }}
                </Button>
                <Button variant="outline" size="sm" class="h-9 bg-white" @click="openSharePage"><ExternalLink class="h-4 w-4 shrink-0" />查看分享页</Button>
              </div>
            </div>
    </div>

    <template v-if="!loading" #footer>
      <Button variant="outline" class="h-10 px-5 text-xs sm:text-sm" @click="$emit('update:open', false)">取消</Button>
      <Button class="h-10 px-5 text-xs sm:text-sm" :disabled="saving" @click="saveSettings(false)">{{ submitLabel }}</Button>
    </template>
  </AppDialog>

  <ConfirmDialog
    :open="resetConfirmOpen"
    title="重置公开分享链接？"
    description="重置后将生成新链接，原链接会立即失效，之前发给面试官或 HR 的链接将无法继续访问。"
    confirm-text="确认重置"
    :destructive="true"
    @update:open="(value) => (resetConfirmOpen = value)"
    @confirm="saveSettings(true)"
  />
</template>
