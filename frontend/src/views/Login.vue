<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted } from "vue"
import { useRouter, useRoute, RouterLink } from "vue-router"
import { useUserStore } from "@/stores/user"
import {
  registerApi,
  resetPasswordApi,
  sendPasswordResetCodeApi,
  sendVerificationCodeApi,
  getUserAgreementApi,
} from "@/api/auth"
import Button from "@/components/ui/button/Button.vue"
import Input from "@/components/ui/input/Input.vue"
import Label from "@/components/ui/label/Label.vue"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"
import BrandLogo from "@/components/common/BrandLogo.vue"
import { Check } from "lucide-vue-next"
import { errorMessage } from "@/utils/errorText"
import { sanitizeRichHtml } from "@/lib/sanitize"

const router = useRouter()
const route = useRoute()
const user = useUserStore()

const isRegister = ref(false)
const isForgotPassword = ref(false)
const agreed = ref(false)
const showAgreementModal = ref(false)
const userAgreementContent = ref("")
const emailPattern = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

const DEFAULT_AGREEMENT_HTML = `
  <h4>一、服务说明</h4>
  <p>ResumeFlow（简历流）为你提供在线简历编辑、AI 辅助优化、信息库管理与 PDF 导出服务。请勿上传违法违规内容或冒用他人身份信息。</p>
  <h4>二、隐私与数据保护</h4>
  <p>你填写的简历数据、上传头像与附件仅用于向你提供编辑、预览、导出与经你主动触发的 AI 优化服务；自带模型 API Key 均经加密存储，你可随时在个人设置与工作区中删除或导出你的数据。</p>
  <h4>三、账号与使用规范</h4>
  <p>请妥善保管账号密码及公开分享链接。AI 生成内容仅供参考，投递前请自行核对所有时间、数据与项目事实。</p>
`

// Login State
const loginEmail = ref("")
const loginPassword = ref("")
const loginError = ref("")
const loginSuccess = ref("")
const loggingIn = ref(false)

// Register State
const regForm = ref({ username: "", email: "", password: "", verification_code: "" })
const regError = ref("")
const regSuccess = ref("")
const registering = ref(false)
const codeSeconds = ref(0)
const sendingCode = ref(false)
let countdownTimer: number | undefined

// Password Reset State
const resetForm = ref({ email: "", verification_code: "", new_password: "" })
const resetError = ref("")
const resetSuccess = ref("")
const resetting = ref(false)
const resetCodeSeconds = ref(0)
const sendingResetCode = ref(false)
let resetCountdownTimer: number | undefined

function redirectTarget(): string {
  const raw = typeof route.query.redirect === "string" ? route.query.redirect.trim() : ""
  if (raw.startsWith("/") && !raw.startsWith("//") && !raw.startsWith("/login") && !raw.startsWith("/register")) {
    return raw
  }
  return "/workspace"
}

onMounted(async () => {
  if (route.path === "/register") {
    isRegister.value = true
  }
  if (route.query.expired === "1") {
    loginError.value = "登录已过期，请重新登录"
  }
  try {
    const res = await getUserAgreementApi()
    userAgreementContent.value = res.user_agreement || ""
  } catch (e) {
    console.error("Failed to load user agreement", e)
  }
})

watch(() => route.path, (newPath) => {
  isRegister.value = newPath === "/register"
  if (isRegister.value) isForgotPassword.value = false
})

function toggleMode(targetPath: string) {
  isForgotPassword.value = false
  router.push({ path: targetPath, query: route.query.redirect ? { redirect: route.query.redirect } : undefined })
}

function showForgotPassword() {
  loginError.value = ""
  loginSuccess.value = ""
  resetError.value = ""
  resetSuccess.value = ""
  resetForm.value.email = loginEmail.value.trim()
  isForgotPassword.value = true
}

function backToLogin() {
  isForgotPassword.value = false
  resetError.value = ""
  resetSuccess.value = ""
}

async function handleLogin() {
  if (loggingIn.value) return
  try {
    loginError.value = ""
    loginSuccess.value = ""
    if (!agreed.value) throw new Error("请先阅读并同意用户协议")
    if (!emailPattern.test(loginEmail.value.trim())) {
      throw new Error("请输入正确的邮箱地址")
    }
    if (!loginPassword.value) throw new Error("请输入密码")
    loggingIn.value = true
    await user.login(loginEmail.value.trim(), loginPassword.value)
    await router.push(redirectTarget())
  } catch (e: unknown) {
    loginError.value = errorMessage(e, "登录失败，请稍后重试")
  } finally {
    loggingIn.value = false
  }
}

async function sendCode() {
  try {
    regError.value = ""
    regSuccess.value = ""
    if (!emailPattern.test(regForm.value.email.trim())) {
      throw new Error("请输入正确的邮箱地址")
    }
    sendingCode.value = true
    await sendVerificationCodeApi(regForm.value.email.trim())
    regSuccess.value = "验证码已发送，如未收到请检查垃圾邮件"
    codeSeconds.value = 60
    countdownTimer = window.setInterval(() => {
      codeSeconds.value -= 1
      if (codeSeconds.value <= 0 && countdownTimer) {
        window.clearInterval(countdownTimer)
        countdownTimer = undefined
      }
    }, 1000)
  } catch (e: unknown) {
    regError.value = errorMessage(e, "验证码发送失败，请稍后重试")
  } finally {
    sendingCode.value = false
  }
}

onUnmounted(() => {
  if (countdownTimer) window.clearInterval(countdownTimer)
  if (resetCountdownTimer) window.clearInterval(resetCountdownTimer)
})

async function handleRegister() {
  if (registering.value) return
  try {
    regError.value = ""
    regSuccess.value = ""
    if (!agreed.value) throw new Error("请先阅读并同意用户协议")
    if (regForm.value.username.trim().length < 2) throw new Error("用户名至少需要 2 个字符")
    const email = regForm.value.email.trim()
    if (!emailPattern.test(email)) {
      throw new Error("请输入正确的邮箱地址")
    }
    if (regForm.value.password.length < 6) throw new Error("密码至少需要 6 个字符")
    if (!/^\d{6}$/.test(regForm.value.verification_code)) throw new Error("请输入 6 位邮箱验证码")
    registering.value = true
    await registerApi({ ...regForm.value, email })
    try {
      await user.login(email, regForm.value.password)
      regForm.value = { username: "", email: "", password: "", verification_code: "" }
      await router.push(redirectTarget())
      return
    } catch {
      // 自动登录兜底失败时回填登录表单并引导登录
      loginEmail.value = email
      loginPassword.value = regForm.value.password
      loginSuccess.value = "注册成功，请直接登录"
      regForm.value = { username: "", email: "", password: "", verification_code: "" }
      await router.push({ path: "/login", query: route.query.redirect ? { redirect: route.query.redirect } : undefined })
    }
  } catch (e: unknown) {
    regError.value = errorMessage(e, "注册失败，请稍后重试")
  } finally {
    registering.value = false
  }
}

async function sendResetCode() {
  try {
    resetError.value = ""
    resetSuccess.value = ""
    if (!emailPattern.test(resetForm.value.email.trim())) {
      throw new Error("请输入正确的邮箱地址")
    }
    sendingResetCode.value = true
    await sendPasswordResetCodeApi(resetForm.value.email.trim())
    resetSuccess.value = "验证码已发送，如未收到请检查垃圾邮件"
    resetCodeSeconds.value = 60
    resetCountdownTimer = window.setInterval(() => {
      resetCodeSeconds.value -= 1
      if (resetCodeSeconds.value <= 0 && resetCountdownTimer) {
        window.clearInterval(resetCountdownTimer)
        resetCountdownTimer = undefined
      }
    }, 1000)
  } catch (e: unknown) {
    resetError.value = errorMessage(e, "验证码发送失败，请稍后重试")
  } finally {
    sendingResetCode.value = false
  }
}

async function handleResetPassword() {
  if (resetting.value) return
  try {
    resetError.value = ""
    resetSuccess.value = ""
    const email = resetForm.value.email.trim()
    if (!emailPattern.test(email)) throw new Error("请输入正确的邮箱地址")
    if (!/^\d{6}$/.test(resetForm.value.verification_code)) throw new Error("请输入 6 位邮箱验证码")
    if (resetForm.value.new_password.length < 6) throw new Error("新密码至少需要 6 个字符")
    resetting.value = true
    await resetPasswordApi({
      email,
      verification_code: resetForm.value.verification_code,
      new_password: resetForm.value.new_password,
    })
    loginEmail.value = email
    loginPassword.value = ""
    loginSuccess.value = "密码已重置，请使用新密码登录"
    resetForm.value = { email: "", verification_code: "", new_password: "" }
    isForgotPassword.value = false
  } catch (e: unknown) {
    resetError.value = errorMessage(e, "重置密码失败，请稍后重试")
  } finally {
    resetting.value = false
  }
}
</script>

<template>
  <div class="grid min-h-screen grid-cols-1 bg-white lg:grid-cols-2">
    <!-- Left Dark Panel -->
    <div class="relative hidden bg-zinc-950 p-12 text-white lg:flex lg:flex-col lg:justify-between overflow-hidden">
      <!-- subtle background decoration -->
      <div class="absolute inset-0 bg-[url('data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNDAiIGhlaWdodD0iNDAiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+PGNpcmNsZSBjeD0iMSIgY3k9IjEiIHI9IjEiIGZpbGw9InJnYmEoMjU1LDI1NSwyNTUsMC4wNSkiLz48L3N2Zz4=')] opacity-50 mix-blend-overlay"></div>
      
      <div class="relative z-base">
        <RouterLink to="/" class="inline-flex w-fit rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white">
          <BrandLogo tone="light" />
        </RouterLink>
      </div>
      
      <div class="relative z-base max-w-lg">
        <h1 class="text-4xl sm:text-5xl font-medium tracking-tight leading-[1.15]">
          你的经历，<br />值得更好的表达。
        </h1>
      </div>
      
      <div class="relative z-base flex flex-col gap-1">
        <p class="text-sm text-zinc-600">&copy; 2026 ResumeFlow</p>
      </div>
    </div>

    <!-- Right Form Area with Flip -->
    <div class="flex flex-col items-center justify-center p-4 sm:p-6 bg-white perspective-1000 relative">
      <!-- mobile logo -->
      <div class="w-full max-w-sm mb-6 lg:hidden">
        <RouterLink to="/" class="inline-flex rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-900">
          <BrandLogo />
        </RouterLink>
      </div>

      <!-- Main Container (No Card Styling) -->
      <div class="relative w-full max-w-sm min-h-[600px] flip-container" :class="{ 'flipped': isRegister }">
        <!-- Flipper -->
        <div class="flipper w-full relative transition-transform duration-700 ease-[cubic-bezier(0.4,0,0.2,1)]">
          <!-- Front: Login -->
          <div class="front w-full bg-white flex flex-col justify-center py-4" :class="isRegister ? 'absolute inset-0 pointer-events-none' : 'relative'" :inert="isRegister" :aria-hidden="isRegister">
            <h1 class="text-2xl font-semibold text-zinc-900 tracking-tight">
              {{ isForgotPassword ? "找回密码" : "欢迎回来" }}
            </h1>
            <p class="mt-2 text-sm text-zinc-500">
              {{ isForgotPassword ? "通过邮箱验证码重置你的登录密码" : "使用邮箱登录你的工作台" }}
            </p>
            
            <div v-if="!isForgotPassword" class="mt-8 flex-1 space-y-5">
              <div>
                <Label class="text-zinc-700 text-xs font-medium">邮箱</Label>
                <Input v-model="loginEmail" type="email" placeholder="请输入邮箱" class="mt-1.5 focus:ring-zinc-900 focus:border-zinc-900 transition-colors" />
              </div>
              <div>
                <div class="flex items-center justify-between">
                  <Label class="text-zinc-700 text-xs font-medium">密码</Label>
                  <button type="button" @click="showForgotPassword" class="text-xs font-medium text-zinc-700 hover:text-zinc-950 hover:underline focus:outline-none">
                    忘记密码？
                  </button>
                </div>
                <Input v-model="loginPassword" type="password" placeholder="请输入密码" class="mt-1.5 focus:ring-zinc-900 focus:border-zinc-900 transition-colors" @keyup.enter="handleLogin" />
              </div>
              <div class="flex items-center gap-2 pt-1">
                <button type="button" role="checkbox" :aria-checked="agreed" aria-label="同意用户协议与隐私政策" @click="agreed = !agreed" class="flex h-4 w-4 shrink-0 items-center justify-center rounded border border-zinc-300 bg-white transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-zinc-900/20" :class="{ '!border-zinc-900 !bg-zinc-900': agreed }">
                  <Check v-if="agreed" class="h-3 w-3 text-white stroke-[3]" />
                </button>
                <span class="text-xs text-zinc-600 select-none">
                  我已阅读并同意
                  <button type="button" @click="showAgreementModal = true" class="text-zinc-900 font-medium hover:underline focus:outline-none">《用户协议》与《隐私政策》</button>
                </span>
              </div>
              <p v-if="loginError" class="text-sm text-red-600">{{ loginError }}</p>
              <p v-if="loginSuccess" class="text-sm text-emerald-600 font-medium">{{ loginSuccess }}</p>
              <Button class="w-full mt-4 h-11" :disabled="loggingIn" @click="handleLogin">{{ loggingIn ? "登录中..." : "登录" }}</Button>
            </div>

            <div v-else class="mt-8 flex-1 space-y-5">
              <div>
                <Label class="text-zinc-700 text-xs font-medium">邮箱</Label>
                <Input v-model="resetForm.email" type="email" placeholder="请输入注册邮箱" class="mt-1.5 focus:ring-zinc-900 focus:border-zinc-900 transition-colors" />
              </div>
              <div>
                <Label class="text-zinc-700 text-xs font-medium">邮箱验证码</Label>
                <div class="mt-1.5 flex gap-2">
                  <Input v-model="resetForm.verification_code" inputmode="numeric" maxlength="6" placeholder="6 位验证码" class="focus:ring-zinc-900 focus:border-zinc-900 transition-colors" />
                  <Button type="button" variant="outline" class="w-32 shrink-0" :disabled="sendingResetCode || resetCodeSeconds > 0" @click="sendResetCode">
                    {{ resetCodeSeconds > 0 ? `${resetCodeSeconds} 秒后重发` : (sendingResetCode ? "发送中..." : "发送验证码") }}
                  </Button>
                </div>
              </div>
              <div>
                <Label class="text-zinc-700 text-xs font-medium">新密码</Label>
                <Input v-model="resetForm.new_password" type="password" placeholder="设置新密码" class="mt-1.5 focus:ring-zinc-900 focus:border-zinc-900 transition-colors" @keyup.enter="handleResetPassword" />
              </div>
              <p v-if="resetError" class="text-sm text-red-600">{{ resetError }}</p>
              <p v-if="resetSuccess" class="text-sm text-emerald-600 font-medium">{{ resetSuccess }}</p>
              <Button class="w-full mt-4 h-11" :disabled="resetting" @click="handleResetPassword">{{ resetting ? "提交中..." : "重置密码" }}</Button>
              <Button type="button" variant="outline" class="w-full h-11" :disabled="resetting" @click="backToLogin">返回登录</Button>
            </div>
            
            <div v-if="!isForgotPassword" class="mt-8 space-y-2 text-center text-sm">
              <div>
                <span class="text-zinc-500">还没有账号？</span>
                <button @click="toggleMode('/register')" class="text-zinc-900 font-medium hover:underline focus:outline-none transition-colors">立即注册</button>
              </div>
              <div>
                <RouterLink to="/help" class="text-xs text-zinc-400 hover:text-zinc-700 hover:underline">遇到登录或验证码问题？查看帮助中心</RouterLink>
              </div>
            </div>
          </div>
          
          <!-- Back: Register -->
          <div class="back w-full bg-white flex flex-col justify-center py-4" :class="isRegister ? 'relative' : 'absolute inset-0 pointer-events-none'" :inert="!isRegister" :aria-hidden="!isRegister">
            <h1 class="text-2xl font-semibold text-zinc-900 tracking-tight">创建账号</h1>
            
            <div class="mt-6 flex-1 space-y-4">
              <div>
                <Label class="text-zinc-700 text-xs font-medium">用户名</Label>
                <Input v-model="regForm.username" placeholder="你的昵称" class="mt-1.5 focus:ring-zinc-900 focus:border-zinc-900 transition-colors" />
              </div>
              <div>
                <Label class="text-zinc-700 text-xs font-medium">邮箱</Label>
                <Input v-model="regForm.email" placeholder="你的邮箱" class="mt-1.5 focus:ring-zinc-900 focus:border-zinc-900 transition-colors" />
              </div>
              <div>
                <Label class="text-zinc-700 text-xs font-medium">密码</Label>
                <Input v-model="regForm.password" type="password" placeholder="设置密码（至少 6 位）" class="mt-1.5 focus:ring-zinc-900 focus:border-zinc-900 transition-colors" @keyup.enter="handleRegister" />
              </div>
              <div>
                <Label class="text-zinc-700 text-xs font-medium">邮箱验证码</Label>
                <div class="mt-1.5 flex gap-2">
                  <Input v-model="regForm.verification_code" inputmode="numeric" maxlength="6" placeholder="6 位验证码" class="focus:ring-zinc-900 focus:border-zinc-900 transition-colors" />
                  <Button type="button" variant="outline" class="w-32 shrink-0" :disabled="sendingCode || codeSeconds > 0" @click="sendCode">
                    {{ codeSeconds > 0 ? `${codeSeconds} 秒后重发` : (sendingCode ? "发送中..." : "发送验证码") }}
                  </Button>
                </div>
              </div>
              <div class="flex items-center gap-2 pt-1">
                <button type="button" role="checkbox" :aria-checked="agreed" aria-label="同意用户协议与隐私政策" @click="agreed = !agreed" class="flex h-4 w-4 shrink-0 items-center justify-center rounded border border-zinc-300 bg-white transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-zinc-900/20" :class="{ '!border-zinc-900 !bg-zinc-900': agreed }">
                  <Check v-if="agreed" class="h-3 w-3 text-white stroke-[3]" />
                </button>
                <span class="text-xs text-zinc-600 select-none">
                  我已阅读并同意
                  <button type="button" @click="showAgreementModal = true" class="text-zinc-900 font-medium hover:underline focus:outline-none">《用户协议》与《隐私政策》</button>
                </span>
              </div>
              <p v-if="regError" class="text-sm text-red-600">{{ regError }}</p>
              <p v-if="regSuccess" class="text-sm text-emerald-600 font-medium">{{ regSuccess }}</p>
              <Button class="w-full mt-2 h-11" :disabled="registering" @click="handleRegister">{{ registering ? "注册中..." : "注册并进入工作台" }}</Button>
            </div>
            
            <div class="mt-6 space-y-2 text-center text-sm">
              <div>
                <span class="text-zinc-500">已有账号？</span>
                <button @click="toggleMode('/login')" class="text-zinc-900 font-medium hover:underline focus:outline-none transition-colors">直接登录</button>
              </div>
              <div>
                <RouterLink to="/help" class="text-xs text-zinc-400 hover:text-zinc-700 hover:underline">收不到验证码？查看帮助中心</RouterLink>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 用户协议弹窗 -->
    <AppDialog
      :open="showAgreementModal"
      title="用户协议与隐私政策"
      max-width-class="max-w-2xl"
      body-class="max-h-[60vh] overflow-y-auto px-6 py-4"
      footer-class="border-t border-zinc-100 px-6 py-4 flex items-center justify-end"
      @update:open="showAgreementModal = $event"
    >
      <div class="prose max-w-none text-sm text-zinc-600 leading-relaxed" v-html="sanitizeRichHtml(userAgreementContent) || DEFAULT_AGREEMENT_HTML"></div>
      <template #footer>
        <Button @click="showAgreementModal = false; agreed = true" class="px-6 py-2.5 rounded-lg">我已阅读并同意</Button>
      </template>
    </AppDialog>
  </div>
</template>

<style scoped>
.perspective-1000 {
  perspective: 1000px;
}
.flipper {
  transform-style: preserve-3d;
}
.flip-container.flipped .flipper {
  transform: rotateY(-180deg);
}
.front, .back {
  backface-visibility: hidden;
  -webkit-backface-visibility: hidden;
}
.front {
  transform: rotateY(0deg);
}
.back {
  transform: rotateY(180deg);
}
</style>
