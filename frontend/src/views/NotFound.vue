<script setup lang="ts">
import { RouterLink } from "vue-router"
import { ArrowLeft, Home } from "lucide-vue-next"
import Button from "@/components/ui/button/Button.vue"
import { useUserStore } from "@/stores/user"

const user = useUserStore()
</script>

<template>
  <main class="flex min-h-[70vh] flex-col items-center justify-center px-6 py-16 text-center">
    <p class="text-xs font-semibold uppercase tracking-[0.2em] text-zinc-400">404</p>
    <h1 class="mt-2 text-2xl font-semibold tracking-tight text-zinc-950 sm:text-3xl">页面不存在或已移动</h1>
    <p class="mt-3 max-w-md text-sm leading-6 text-zinc-500">
      你访问的地址可能已失效或输入有误，可以返回工作区或首页继续编辑简历。
    </p>
    <div class="mt-7 flex flex-wrap items-center justify-center gap-3">
      <RouterLink :to="user.token ? '/workspace' : '/'">
        <Button class="h-10 px-5">
          <Home class="h-4 w-4" />
          <span>{{ user.token ? "返回工作区" : "返回首页" }}</span>
        </Button>
      </RouterLink>
      <RouterLink to="/help">
        <Button variant="outline" class="h-10 px-5">
          <ArrowLeft class="h-4 w-4" />
          <span>帮助中心</span>
        </Button>
      </RouterLink>
    </div>
  </main>
</template>
