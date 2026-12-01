<script setup lang="ts">
import { RouterLink, useRouter, useRoute } from "vue-router"
import { computed, onMounted, onUnmounted, ref } from "vue"
import { Bell, ChevronDown, CircleHelp, LayoutDashboard, LayoutTemplate, Files, LogOut, Sparkles, UserRound, Menu, X } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import BrandLogo from "@/components/common/BrandLogo.vue"
import FlowPointIcon from "@/components/ui/FlowPointIcon.vue"
import { useUserStore } from "@/stores/user"

const user = useUserStore()
const router = useRouter()
const route = useRoute()
const loggedIn = computed(() => Boolean(user.token))
const mobileMenuOpen = ref(false)
const userMenuOpen = ref(false)
const userInitial = computed(() => (user.userInfo?.username || "V").trim().slice(0, 1).toUpperCase() || "V")

function handleEscape(event: KeyboardEvent) {
  if (event.key === "Escape") {
    userMenuOpen.value = false
    mobileMenuOpen.value = false
  }
}

onMounted(() => {
  window.addEventListener("keydown", handleEscape)
  if (user.token && !user.userInfo) user.getUserInfo().catch(() => user.logout())
})

onUnmounted(() => {
  window.removeEventListener("keydown", handleEscape)
})

function logout() {
  mobileMenuOpen.value = false
  userMenuOpen.value = false
  user.logout()
  router.push("/")
}
</script>

<template>
  <div class="min-h-screen bg-zinc-50/50">
    <header class="sticky top-0 z-sticky border-b border-zinc-200/60 bg-white/80 backdrop-blur-md">
      <div class="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <RouterLink to="/" class="inline-flex items-center rounded-lg transition-opacity hover:opacity-80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-500" @click="mobileMenuOpen = false">
          <BrandLogo />
        </RouterLink>
        
        <!-- Desktop Navigation（已登录精简为 模板中心 + 帮助 + 进入工作区 + 头像菜单，杜绝横溢） -->
        <nav class="hidden sm:flex items-center gap-2 text-sm font-medium text-zinc-600">
          <RouterLink 
            class="flex shrink-0 items-center gap-1.5 rounded-md px-3 py-2 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
            :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/templates' }"
            to="/templates"
          >
            <LayoutTemplate class="h-4 w-4" />
            <span>模板中心</span>
          </RouterLink>
          <RouterLink
            class="flex shrink-0 items-center gap-1.5 rounded-md px-3 py-2 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
            :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/help' || route.path === '/workspace/help' }"
            :to="loggedIn ? '/workspace/help' : '/help'"
          >
            <CircleHelp class="h-4 w-4" />
            <span>帮助中心</span>
          </RouterLink>
          
          <template v-if="loggedIn">
            <RouterLink to="/workspace" class="ml-1 shrink-0">
              <Button size="sm" class="h-9 px-4 rounded-lg shrink-0">
                <Sparkles class="h-4 w-4 shrink-0" />
                <span class="whitespace-nowrap">进入工作区</span>
              </Button>
            </RouterLink>
            <div class="relative ml-1">
              <button
                type="button"
                class="flex h-9 items-center gap-2 rounded-lg border border-zinc-200/80 bg-white px-2.5 text-sm font-medium text-zinc-700 transition-colors hover:bg-wb-hover hover:text-zinc-900"
                :aria-expanded="userMenuOpen"
                @click="userMenuOpen = !userMenuOpen"
              >
                <span class="grid h-6 w-6 shrink-0 place-items-center overflow-hidden rounded-full bg-zinc-900 text-xs font-semibold text-white">
                  <img v-if="user.userInfo?.avatar_url" :src="user.userInfo.avatar_url" alt="" class="h-full w-full object-cover" />
                  <template v-else>{{ userInitial }}</template>
                </span>
                <span class="max-w-[96px] truncate">{{ user.userInfo?.username || '用户' }}</span>
                <ChevronDown class="h-3.5 w-3.5 text-zinc-400 transition-transform" :class="userMenuOpen ? 'rotate-180' : ''" />
              </button>
              <div v-if="userMenuOpen" class="fixed inset-0 z-scrim" @click="userMenuOpen = false"></div>
              <div v-if="userMenuOpen" class="absolute right-0 top-full z-popover mt-1.5 w-48 space-y-0.5 rounded-xl border border-zinc-200 bg-white p-1.5 shadow-wb-dropdown">
                <RouterLink class="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900" to="/workspace/resumes" @click="userMenuOpen = false">
                  <Files class="h-4 w-4 text-zinc-400" /><span>我的简历</span>
                </RouterLink>
                <RouterLink class="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900" to="/workspace/ai-records" @click="userMenuOpen = false">
                  <FlowPointIcon class="h-4 w-4 text-zinc-400" /><span>Flow Points</span>
                </RouterLink>
                <RouterLink class="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900" to="/workspace/announcements" @click="userMenuOpen = false">
                  <Bell class="h-4 w-4 text-zinc-400" /><span>公告</span>
                </RouterLink>
                <RouterLink v-if="user.userInfo?.role === 'admin'" class="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900" to="/workspace/admin" @click="userMenuOpen = false">
                  <LayoutDashboard class="h-4 w-4 text-zinc-400" /><span>管理后台</span>
                </RouterLink>
                <RouterLink class="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900" to="/workspace/profile" @click="userMenuOpen = false">
                  <UserRound class="h-4 w-4 text-zinc-400" /><span>个人资料</span>
                </RouterLink>
                <div class="my-1 h-px bg-zinc-100"></div>
                <button type="button" class="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-zinc-500 hover:bg-red-50 hover:text-red-600" @click="logout">
                  <LogOut class="h-4 w-4" /><span>退出登录</span>
                </button>
              </div>
            </div>
          </template>
          
          <template v-else>
            <RouterLink to="/workspace" class="ml-2 shrink-0">
              <Button size="sm" class="h-9 px-4 rounded-lg shrink-0">
                <Sparkles class="h-4 w-4 shrink-0" />
                <span class="whitespace-nowrap">开始使用</span>
              </Button>
            </RouterLink>
          </template>
        </nav>

        <!-- Mobile Navigation Trigger & Shortcuts -->
        <div class="flex sm:hidden items-center gap-1.5">
          <template v-if="!loggedIn">
            <RouterLink 
              class="flex shrink-0 items-center gap-1.5 rounded-md p-2 text-zinc-600 transition-colors hover:bg-zinc-100 hover:text-zinc-900 text-xs font-medium"
              :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/templates' }"
              to="/templates"
            >
              <LayoutTemplate class="h-4 w-4" />
              <span>模板</span>
            </RouterLink>
            <RouterLink
              class="flex shrink-0 items-center gap-1.5 rounded-md p-2 text-zinc-600 transition-colors hover:bg-zinc-100 hover:text-zinc-900 text-xs font-medium"
              :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/help' }"
              to="/help"
            >
              <CircleHelp class="h-4 w-4" />
              <span>帮助</span>
            </RouterLink>
            <RouterLink to="/workspace" class="shrink-0">
              <Button size="sm" class="h-8 px-2 min-[420px]:px-3 rounded-lg text-xs shrink-0" aria-label="开始使用">
                <Sparkles class="h-3.5 w-3.5 shrink-0" />
                <span class="hidden whitespace-nowrap min-[420px]:inline">开始使用</span>
              </Button>
            </RouterLink>
          </template>
          <template v-else>
            <RouterLink 
              class="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-zinc-900 text-white text-xs font-medium hover:bg-zinc-800 transition-colors mr-1"
              to="/workspace"
              @click="mobileMenuOpen = false"
            >
              <Sparkles class="h-3.5 w-3.5" />
              <span>工作区</span>
            </RouterLink>
            <button 
              @click="mobileMenuOpen = !mobileMenuOpen" 
              class="p-2 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-zinc-100 focus:outline-none transition-colors"
              aria-label="打开菜单"
            >
              <Menu v-if="!mobileMenuOpen" class="h-5 w-5" />
              <X v-else class="h-5 w-5" />
            </button>
          </template>
        </div>
      </div>

      <!-- Mobile Dropdown Menu (Logged In) -->
      <Transition name="mobile-menu">
        <div v-if="loggedIn && mobileMenuOpen" class="sm:hidden absolute top-full left-0 right-0 border-b border-zinc-200/80 bg-white/95 backdrop-blur-xl px-4 py-4 space-y-1 shadow-wb-popup z-popover">
          <RouterLink 
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900 transition-colors"
            :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/templates' }"
            to="/templates"
            @click="mobileMenuOpen = false"
          >
            <LayoutTemplate class="h-4 w-4 text-zinc-500" />
            <span>模板中心</span>
          </RouterLink>
          <RouterLink
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900 transition-colors"
            :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/workspace/help' }"
            to="/workspace/help"
            @click="mobileMenuOpen = false"
          >
            <CircleHelp class="h-4 w-4 text-zinc-500" />
            <span>帮助中心</span>
          </RouterLink>
          <RouterLink
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900 transition-colors"
            :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/workspace/announcements' }"
            to="/workspace/announcements"
            @click="mobileMenuOpen = false"
          >
            <Bell class="h-4 w-4 text-zinc-500" />
            <span>公告</span>
          </RouterLink>
          <RouterLink
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900 transition-colors"
            :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/workspace/ai-records' }"
            to="/workspace/ai-records"
            @click="mobileMenuOpen = false"
          >
            <FlowPointIcon class="h-4 w-4 text-zinc-500" />
            <span>Flow Points</span>
          </RouterLink>
          <RouterLink
            v-if="user.userInfo?.role === 'admin'"
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900 transition-colors"
            :class="{ 'bg-zinc-100 text-zinc-900': route.path.startsWith('/workspace/admin') }"
            to="/workspace/admin"
            @click="mobileMenuOpen = false"
          >
            <LayoutDashboard class="h-4 w-4 text-zinc-500" />
            <span>管理后台</span>
          </RouterLink>
          <RouterLink 
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900 transition-colors"
            :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/workspace/resumes' }"
            to="/workspace/resumes"
            @click="mobileMenuOpen = false"
          >
            <Files class="h-4 w-4 text-zinc-500" />
            <span>我的简历</span>
          </RouterLink>
          <RouterLink
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-100 hover:text-zinc-900 transition-colors"
            :class="{ 'bg-zinc-100 text-zinc-900': route.path === '/workspace/profile' }"
            to="/workspace/profile"
            @click="mobileMenuOpen = false"
          >
            <UserRound class="h-4 w-4 text-zinc-500" />
            <span>{{ user.userInfo?.username || '用户信息' }}</span>
          </RouterLink>
          <button 
            class="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-500 hover:bg-red-50 hover:text-red-600 transition-colors"
            @click="logout"
          >
            <LogOut class="h-4 w-4" />
            <span>退出登录</span>
          </button>
        </div>
      </Transition>
    </header>
    <div
      v-if="loggedIn && mobileMenuOpen"
      class="fixed inset-0 z-raised sm:hidden"
      aria-hidden="true"
      @click="mobileMenuOpen = false"
    ></div>
    <slot />
  </div>
</template>

<style scoped>
.mobile-menu-enter-active,
.mobile-menu-leave-active {
  transition: opacity 0.2s ease, transform 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}
.mobile-menu-enter-from,
.mobile-menu-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}
</style>
