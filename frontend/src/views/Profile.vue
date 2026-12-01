<script setup lang="ts">
import { errorMessage } from "@/utils/errorText"
import { newRequestId } from "@/utils/requestId"
import { toPlainText, toSummary } from "@/utils/text"
import { computed, onMounted, ref, watch } from "vue"
import { useRoute } from "vue-router"
import WorkspacePage from "@/components/workspace/WorkspacePage.vue"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"
import Button from "@/components/ui/button/Button.vue"
import Input from "@/components/ui/input/Input.vue"
import Label from "@/components/ui/label/Label.vue"
import Select from "@/components/ui/select/Select.vue"
import RichTextEditor from "@/components/admin/RichTextEditor.vue"
import { changePasswordApi, updateProfileApi } from "@/api/auth"
import { getMyFeedbacksApi, submitFeedbackApi, type FeedbackItem, type FeedbackPageData } from "@/api/feedback"
import { useUserStore } from "@/stores/user"
import { Inbox, Loader2, Lock, MessageSquare, RefreshCw, Send, ShieldCheck, User } from "lucide-vue-next"
import { sanitizeFeedbackHtml } from "@/lib/sanitize"
import { showGlobalToast } from "@/utils/toast"

const SEEN_REPLIES_KEY = "resumeflow_seen_feedback_replies"

function loadSeenReplies(): Record<string, string> {
  try {
    const raw = localStorage.getItem(SEEN_REPLIES_KEY)
    return raw ? JSON.parse(raw) : {}
  } catch {
    return {}
  }
}

const seenReplies = ref<Record<string, string>>(loadSeenReplies())

function replySignature(item: FeedbackItem) {
  return `${item.reply_time || ""}:${(item.admin_reply || "").trim()}`
}

function isUnreadReply(item: FeedbackItem) {
  if (!item.admin_reply?.trim()) return false
  return seenReplies.value[String(item.id)] !== replySignature(item)
}

function markReplySeen(item: FeedbackItem) {
  if (!item.admin_reply?.trim()) return
  const next = { ...seenReplies.value, [String(item.id)]: replySignature(item) }
  seenReplies.value = next
  try {
    localStorage.setItem(SEEN_REPLIES_KEY, JSON.stringify(next))
  } catch {
    // 忽略存储受限环境
  }
}

const user = useUserStore()
const route = useRoute()
const username = ref("")
const profileSaving = ref(false)

const passwordForm = ref({ current_password: "", new_password: "", confirm_password: "" })
const passwordSaving = ref(false)

const VALID_TABS = ["profile", "password", "feedback"] as const
type ProfileTab = (typeof VALID_TABS)[number]

function normalizeTab(raw: unknown): ProfileTab {
  const value = Array.isArray(raw) ? raw[0] : raw
  return typeof value === "string" && (VALID_TABS as readonly string[]).includes(value)
    ? (value as ProfileTab)
    : "profile"
}

const activeTab = ref<ProfileTab>(normalizeTab(route.query.tab))

const categoryOptions = [
  { label: "简历编辑", value: "简历编辑" },
  { label: "AI 智能生成", value: "AI 智能生成" },
  { label: "导入解析", value: "导入解析" },
  { label: "模板与导出", value: "模板与导出" },
  { label: "账号与设置", value: "账号与设置" },
  { label: "其他意见", value: "其他意见" },
]
const feedbackCategory = ref("简历编辑")
const feedbackContent = ref("")
const feedbackContact = ref("")
const feedbackSubmitting = ref(false)
// 幂等键：提交失败后重试复用同一个，服务端不会多开一张工单。
const feedbackRequestId = ref("")
const feedbacksLoading = ref(false)
const feedbackView = ref<"submit" | "history">("submit")
const myFeedbacks = ref<FeedbackPageData<FeedbackItem>>({ items: [], total: 0, page: 1, page_size: 10 })
const feedbackDialog = ref<"preview" | "reply" | null>(null)
const selectedFeedback = ref<FeedbackItem | null>(null)

const hasFeedbackContent = computed(() => {
  const html = feedbackContent.value || ""
  return Boolean(toPlainText(html).trim() || /<img\b/i.test(html))
})
const unreadReplyCount = computed(() => myFeedbacks.value.items.filter((item) => isUnreadReply(item)).length)

onMounted(async () => {
  if (!user.userInfo) await user.getUserInfo()
  username.value = user.userInfo?.username || ""
  await loadMyFeedbacks()
})

watch(activeTab, (value) => {
  if (value === "feedback") loadMyFeedbacks()
})

watch(() => route.query.tab, (newTab) => {
  if (newTab !== undefined) {
    activeTab.value = normalizeTab(newTab)
  }
})

async function saveProfile() {
  try {
    profileSaving.value = true
    user.userInfo = await updateProfileApi({ username: username.value })
    showGlobalToast("用户名已成功更新", "success")
  } catch (e: unknown) {
    showGlobalToast(errorMessage(e, "更新失败，请重试"), "error")
  } finally {
    profileSaving.value = false
  }
}

async function savePassword() {
  if (passwordSaving.value) return
  try {
    passwordSaving.value = true
    if (passwordForm.value.new_password !== passwordForm.value.confirm_password) {
      throw new Error("两次输入的新密码不一致")
    }
    if (passwordForm.value.new_password.length < 6) {
      throw new Error("新密码长度不能少于6位")
    }
    const { access_token } = await changePasswordApi({
      current_password: passwordForm.value.current_password,
      new_password: passwordForm.value.new_password,
    })
    // 旧 token 已被吊销，留着它下一个请求就 401；换成后端刚签发的那份。
    if (access_token) user.setToken(access_token)
    passwordForm.value = { current_password: "", new_password: "", confirm_password: "" }
    showGlobalToast("密码已成功修改，其他设备需重新登录", "success")
  } catch (e: unknown) {
    showGlobalToast(errorMessage(e, "修改密码失败，请核对当前密码"), "error")
  } finally {
    passwordSaving.value = false
  }
}

async function submitFeedback() {
  const content = feedbackContent.value.trim()
  if (!hasFeedbackContent.value || !content || feedbackSubmitting.value) {
    if (!hasFeedbackContent.value) showGlobalToast("请先填写反馈内容或插入截图", "error")
    return
  }
  feedbackSubmitting.value = true
  feedbackRequestId.value = feedbackRequestId.value || newRequestId()
  try {
    await submitFeedbackApi({
      category: feedbackCategory.value,
      content,
      contact: feedbackContact.value.trim() || undefined,
      request_id: feedbackRequestId.value,
    })
    feedbackRequestId.value = ""
    showGlobalToast("反馈已提交，我们会尽快处理。", "success")
    feedbackContent.value = ""
    feedbackContact.value = ""
    await loadMyFeedbacks(1)
    feedbackView.value = "history"
  } catch (err: unknown) {
    showGlobalToast(errorMessage(err, "反馈提交失败"), "error")
  } finally {
    feedbackSubmitting.value = false
  }
}

async function loadMyFeedbacks(page = 1) {
  feedbacksLoading.value = true
  try {
    myFeedbacks.value = await getMyFeedbacksApi({ page, page_size: myFeedbacks.value.page_size })
  } catch (err: unknown) {
    showGlobalToast(errorMessage(err, "反馈列表加载失败"), "error")
  } finally {
    feedbacksLoading.value = false
  }
}

function formatDate(value?: string | null) {
  if (!value) return ""
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" }).format(date)
}

function feedbackStatusText(value: FeedbackItem["status"]) {
  return ({ open: "待处理", processing: "处理中", resolved: "已解决", closed: "已关闭" } as Record<string, string>)[value] || value
}

function feedbackStatusClass(value: FeedbackItem["status"]) {
  if (value === "resolved") return "bg-emerald-50 text-emerald-700 ring-emerald-600/20"
  if (value === "closed") return "bg-zinc-100 text-zinc-600 ring-zinc-500/20"
  if (value === "processing") return "bg-blue-50 text-blue-700 ring-blue-600/20"
  return "bg-amber-50 text-amber-700 ring-amber-600/20"
}

function openFeedbackDialog(item: FeedbackItem, type: "preview" | "reply") {
  selectedFeedback.value = item
  feedbackDialog.value = type
  if (type === "reply") markReplySeen(item)
}

function closeFeedbackDialog() {
  feedbackDialog.value = null
  selectedFeedback.value = null
}

const navItems = [
  { id: "profile" as const, label: "基本信息", icon: User },
  { id: "password" as const, label: "修改密码", icon: Lock },
  { id: "feedback" as const, label: "意见反馈", icon: MessageSquare },
]
</script>

<template>
  <WorkspacePage background="muted">
    <main class="mx-auto max-w-5xl px-4 py-8 sm:px-6 lg:py-12">
      
      <!-- Page Header -->
      <header class="mb-7">
        <h1 class="text-2xl sm:text-3xl font-semibold tracking-tight text-zinc-950">个人中心</h1>
      </header>

      <!-- Main Layout Grid -->
      <div class="grid gap-6 lg:grid-cols-[280px_1fr] items-start">
        
        <!-- Left Sidebar: Unified Minimal Card (User Info + Navigation) -->
        <aside class="space-y-4">
          <div class="rounded-xl bg-white p-5 ring-1 ring-zinc-200/70">
            <!-- User Info Header -->
            <div class="flex items-center justify-between pb-5 mb-5 border-b border-zinc-100 px-2">
              <div class="min-w-0 flex-1 pr-2">
                <p class="text-base font-semibold text-zinc-900 truncate">{{ username || '未设置用户名' }}</p>
                <p class="text-xs text-zinc-400 mt-0.5 truncate">{{ user.userInfo?.email }}</p>
              </div>
              <span class="shrink-0 flex items-center gap-1 px-2.5 py-1 rounded-lg bg-zinc-100 text-zinc-700 text-xs font-medium">
                <ShieldCheck class="w-3.5 h-3.5 text-zinc-600" />
                <span>{{ user.userInfo?.role === 'admin' ? '管理员' : '用户' }}</span>
              </span>
            </div>

            <!-- Desktop Navigation Menu -->
            <nav class="hidden lg:space-y-1.5 lg:block">
              <button 
                v-for="item in navItems" 
                :key="item.id"
                type="button"
                @click="activeTab = item.id"
                class="flex w-full items-center gap-3.5 rounded-lg px-4 py-3 text-left text-sm font-medium transition-colors duration-100"
                :class="activeTab === item.id ? 'bg-zinc-900 text-white font-semibold ' : 'text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900'"
              >
                <component :is="item.icon" class="h-5 w-5" />
                <span class="flex-1">{{ item.label }}</span>
                <span
                  v-if="item.id === 'feedback' && unreadReplyCount > 0"
                  class="rounded-full bg-blue-600 px-1.5 py-0.5 text-xs font-semibold leading-none text-white"
                >
                  {{ unreadReplyCount }}
                </span>
              </button>
            </nav>

            <!-- Mobile Navigation Menu -->
            <div v-scroll-hint class="flex gap-2 overflow-x-auto lg:hidden pb-1">
              <button 
                v-for="item in navItems" 
                :key="item.id"
                type="button"
                @click="activeTab = item.id"
                class="flex-1 flex items-center justify-center gap-1.5 rounded-lg py-2.5 px-3 text-xs font-medium whitespace-nowrap shrink-0 transition-colors duration-100"
                :class="activeTab === item.id ? 'bg-zinc-900 text-white font-semibold ' : 'text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900'"
              >
                <component :is="item.icon" class="h-4 w-4" />
                <span>{{ item.label }}</span>
                <span
                  v-if="item.id === 'feedback' && unreadReplyCount > 0"
                  class="h-2 w-2 rounded-full bg-blue-500"
                  aria-label="有未读回复"
                ></span>
              </button>
            </div>
          </div>
        </aside>

        <!-- Right Main Content Area -->
        <section class="rounded-xl bg-white p-6 sm:p-10 ring-1 ring-zinc-200/70 lg:min-h-[480px] flex flex-col justify-between">
          
          <!-- Tab 1: Profile Settings -->
          <div v-if="activeTab === 'profile'" class="space-y-6 flex-1 flex flex-col justify-between">
            <div>
              <div class="border-b border-zinc-100 pb-4 mb-6">
                <h2 class="text-lg font-semibold text-zinc-900 tracking-tight">基本信息</h2>
              </div>

              <div class="space-y-6 max-w-2xl">
                <div class="space-y-2">
                  <Label class="text-zinc-700 text-xs font-medium">登录邮箱</Label>
                  <Input :model-value="user.userInfo?.email || ''" disabled class="bg-zinc-50 border-zinc-200 text-zinc-500 h-11 w-full rounded-lg" />
                </div>

                <div class="space-y-2">
                  <Label class="text-zinc-700 text-xs font-medium">用户名</Label>
                  <Input v-model="username" maxlength="50" placeholder="请输入用户名" class="border-zinc-200 focus-visible:ring-zinc-900 transition-colors h-11 w-full rounded-lg" />
                </div>
              </div>
            </div>

            <div class="pt-6 border-t border-zinc-100 flex justify-end">
              <Button @click="saveProfile" :disabled="profileSaving" class="h-11 px-8 rounded-lg text-sm font-semibold">
                <Loader2 v-if="profileSaving" class="h-4 w-4 shrink-0 animate-spin" />
                <span>保存更改</span>
              </Button>
            </div>
          </div>

          <!-- Tab 2: Password Settings -->
          <div v-else-if="activeTab === 'password'" class="space-y-6 flex-1 flex flex-col justify-between">
            <div>
              <div class="border-b border-zinc-100 pb-4 mb-6">
                <h2 class="text-lg font-semibold text-zinc-900 tracking-tight">修改密码</h2>
              </div>

              <div class="space-y-6 max-w-2xl">
                <div class="space-y-2">
                  <Label class="text-zinc-700 text-xs font-medium">当前密码</Label>
                  <Input v-model="passwordForm.current_password" type="password" placeholder="当前密码" class="border-zinc-200 focus-visible:ring-zinc-900 transition-colors h-11 w-full rounded-lg" />
                </div>
                <div class="space-y-2">
                  <Label class="text-zinc-700 text-xs font-medium">新密码</Label>
                  <Input v-model="passwordForm.new_password" type="password" placeholder="至少 6 位新密码" class="border-zinc-200 focus-visible:ring-zinc-900 transition-colors h-11 w-full rounded-lg" />
                </div>
                <div class="space-y-2">
                  <Label class="text-zinc-700 text-xs font-medium">确认新密码</Label>
                  <Input v-model="passwordForm.confirm_password" type="password" placeholder="再次输入新密码" class="border-zinc-200 focus-visible:ring-zinc-900 transition-colors h-11 w-full rounded-lg" @keyup.enter="savePassword" />
                </div>
              </div>
            </div>

            <div class="pt-6 border-t border-zinc-100 flex justify-end">
              <Button @click="savePassword" :disabled="passwordSaving" class="h-11 px-8 rounded-lg text-sm font-semibold">
                <Loader2 v-if="passwordSaving" class="h-4 w-4 shrink-0 animate-spin" />
                <span>更新密码</span>
              </Button>
            </div>
          </div>

          <!-- Tab 3: Feedback -->
          <div v-else-if="activeTab === 'feedback'" class="flex flex-1 flex-col">
            <div class="mb-6 flex flex-col gap-4 border-b border-zinc-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
              <h2 class="text-lg font-semibold tracking-tight text-zinc-900">意见反馈</h2>
              <div class="grid grid-cols-2 rounded-lg bg-zinc-100 p-1 text-xs font-medium text-zinc-500 sm:w-56">
                <button
                  type="button"
                  class="rounded-md px-3 py-2 transition"
                  :class="feedbackView === 'submit' ? 'bg-white text-zinc-900' : 'hover:text-zinc-900'"
                  @click="feedbackView = 'submit'"
                >
                  提交反馈
                </button>
                <button
                  type="button"
                  class="inline-flex items-center justify-center gap-1.5 rounded-md px-3 py-2 transition"
                  :class="feedbackView === 'history' ? 'bg-white text-zinc-900' : 'hover:text-zinc-900'"
                  @click="feedbackView = 'history'; loadMyFeedbacks(myFeedbacks.page)"
                >
                  <span>反馈历史</span>
                  <span v-if="unreadReplyCount > 0" class="rounded-full bg-blue-600 px-1.5 py-px text-xs font-semibold leading-tight text-white">{{ unreadReplyCount }}</span>
                </button>
              </div>
            </div>

            <div v-if="feedbackView === 'submit'" class="flex flex-1 flex-col justify-between">
              <div class="space-y-6 max-w-3xl">
                <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-6">
                  <div class="space-y-2">
                    <Label class="text-xs font-medium text-zinc-700">所属模块</Label>
                    <Select v-model="feedbackCategory" :options="categoryOptions" class="h-11 w-full rounded-lg border-zinc-200 transition-colors focus:border-zinc-900 focus:ring-zinc-900" />
                  </div>
                  <div class="space-y-2">
                    <Label class="text-xs font-medium text-zinc-700">联系方式 (可选)</Label>
                    <Input v-model="feedbackContact" placeholder="手机号、微信或邮箱" class="h-11 w-full rounded-lg border-zinc-200 transition-colors focus-visible:ring-zinc-900" />
                  </div>
                </div>
                <div class="space-y-2">
                  <Label class="text-xs font-medium text-zinc-700">反馈内容</Label>
                  <RichTextEditor v-model="feedbackContent" placeholder="写下您遇到的问题或建议 (支持插入图片)..." upload-type="user" compact />
                </div>
              </div>

              <div class="mt-8 flex justify-end border-t border-zinc-100 pt-6">
                <Button @click="submitFeedback" :disabled="feedbackSubmitting || !hasFeedbackContent" class="h-11 rounded-lg px-8 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50">
                  <Loader2 v-if="feedbackSubmitting" class="h-4 w-4 shrink-0 animate-spin" />
                  <Send v-else class="h-4 w-4 shrink-0" />
                  <span>提交反馈</span>
                </Button>
              </div>
            </div>

            <div v-else class="flex flex-1 flex-col">
              <div class="mb-4 flex items-center justify-between gap-3">
                <div>
                  <h3 class="text-sm font-semibold text-zinc-900">反馈历史</h3>
                  <p class="mt-1 text-xs text-zinc-400">共 {{ myFeedbacks.total }} 条记录</p>
                </div>
                <button class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-600 transition hover:bg-wb-hover" @click="loadMyFeedbacks(myFeedbacks.page)">
                  <RefreshCw class="h-3.5 w-3.5" :class="{ 'animate-spin': feedbacksLoading }" />
                  刷新
                </button>
              </div>

              <div v-if="feedbacksLoading && !myFeedbacks.items.length" class="flex h-48 items-center justify-center rounded-xl border border-zinc-100 text-sm text-zinc-400">
                <Loader2 class="mr-2 h-4 w-4 animate-spin" />
                正在加载
              </div>

              <div v-else-if="!myFeedbacks.items.length" class="flex h-48 flex-col items-center justify-center rounded-xl border border-dashed border-zinc-200 text-sm text-zinc-400">
                <Inbox class="mb-2 h-5 w-5" />
                暂无反馈记录
              </div>

              <div v-else class="overflow-hidden rounded-xl border border-zinc-200 bg-white">
                <ul class="divide-y divide-zinc-100">
                  <li v-for="item in myFeedbacks.items" :key="item.id" class="bg-white px-4 py-4 transition hover:bg-wb-hover sm:px-5">
                    <div class="flex flex-col">
                      <div class="flex flex-wrap items-center gap-2">
                        <span class="truncate text-sm font-semibold text-zinc-900">{{ item.category || '意见反馈' }}</span>
                        <span class="rounded-full px-2 py-1 text-xs ring-1 ring-inset" :class="feedbackStatusClass(item.status)">{{ feedbackStatusText(item.status) }}</span>
                        <span v-if="item.admin_reply" class="rounded-full bg-emerald-50 px-2 py-1 text-xs font-medium text-emerald-700">已回复</span>
                        <span v-if="isUnreadReply(item)" class="rounded-full bg-blue-50 px-2 py-1 text-xs font-medium text-blue-700 ring-1 ring-inset ring-blue-200">新回复</span>
                      </div>
                      <p class="mt-2 line-clamp-2 text-xs leading-5 text-zinc-600">
                        {{ toSummary(item.content, 120) || "（含图片附件）" }}
                      </p>
                      <div class="mt-3.5 flex items-center justify-between gap-3 pt-3 border-t border-zinc-100/80">
                        <span class="text-xs text-zinc-400 font-medium shrink-0">{{ formatDate(item.create_time) }}</span>
                        <div class="flex items-center gap-2 shrink-0">
                          <button class="h-8 rounded-lg border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-700 transition hover:bg-wb-hover active:scale-95 whitespace-nowrap shrink-0" @click="openFeedbackDialog(item, 'preview')">预览</button>
                          <button
                            class="h-8 rounded-lg border px-3 text-xs font-medium transition active:scale-95 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap shrink-0"
                            :class="item.admin_reply ? 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100' : 'border-zinc-200 bg-zinc-50 text-zinc-400'"
                            :disabled="!item.admin_reply"
                            @click="openFeedbackDialog(item, 'reply')"
                          >
                            查看回复
                          </button>
                        </div>
                      </div>
                    </div>
                  </li>
                </ul>
              </div>

              <div v-if="myFeedbacks.total > myFeedbacks.page_size" class="mt-4 flex items-center justify-end gap-2">
                <button class="h-8 rounded-lg border border-zinc-200 px-3 text-xs font-medium text-zinc-600 disabled:cursor-not-allowed disabled:opacity-40" :disabled="myFeedbacks.page <= 1 || feedbacksLoading" @click="loadMyFeedbacks(myFeedbacks.page - 1)">上一页</button>
                <span class="text-xs text-zinc-400">{{ myFeedbacks.page }} / {{ Math.max(1, Math.ceil(myFeedbacks.total / myFeedbacks.page_size)) }}</span>
                <button class="h-8 rounded-lg border border-zinc-200 px-3 text-xs font-medium text-zinc-600 disabled:cursor-not-allowed disabled:opacity-40" :disabled="myFeedbacks.page >= Math.ceil(myFeedbacks.total / myFeedbacks.page_size) || feedbacksLoading" @click="loadMyFeedbacks(myFeedbacks.page + 1)">下一页</button>
              </div>
            </div>
          </div>

        </section>
      </div>
    </main>

    <AppDialog
      :open="Boolean(feedbackDialog && selectedFeedback)"
      :title="feedbackDialog === 'preview' ? '反馈预览' : '管理员回复'"
      :description="selectedFeedback ? `${selectedFeedback.category || '意见反馈'} · ${feedbackStatusText(selectedFeedback.status)} · ${formatDate(selectedFeedback.create_time)}` : ''"
      max-width-class="max-w-2xl"
      panel-class="max-h-[85vh]"
      header-class="border-b border-zinc-100 px-6 py-4"
      body-class="flex-1 overflow-y-auto p-6"
      footer-class="flex justify-end border-t border-zinc-100 bg-zinc-50/50 px-6 py-4"
      @update:open="(val) => { if (!val) closeFeedbackDialog() }"
    >
      <template v-if="selectedFeedback">
        <div v-if="feedbackDialog === 'preview'" class="prose prose-sm max-w-none prose-zinc text-zinc-700 [&_img]:my-2 [&_img]:max-w-full [&_img]:rounded-xl" v-html="sanitizeFeedbackHtml(selectedFeedback.content)"></div>
        <div v-else>
          <div v-if="selectedFeedback.admin_reply" class="rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-950 ring-1 ring-emerald-600/10">
            <div class="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span class="text-xs font-semibold text-emerald-700">管理员回复</span>
              <span v-if="selectedFeedback.reply_time" class="text-xs text-emerald-700/70">{{ formatDate(selectedFeedback.reply_time) }}</span>
            </div>
            <p class="whitespace-pre-wrap leading-relaxed">{{ selectedFeedback.admin_reply }}</p>
          </div>
          <div v-else class="flex h-32 items-center justify-center rounded-xl border border-dashed border-zinc-200 text-sm text-zinc-400">暂无回复</div>
        </div>
      </template>
      <template #footer>
        <Button class="h-10 px-6 text-sm" @click="closeFeedbackDialog">关闭</Button>
      </template>
    </AppDialog>
  </WorkspacePage>
</template>
