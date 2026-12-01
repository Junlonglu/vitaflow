<script setup lang="ts">
import { RouterLink } from "vue-router"
import HeroSection from "@/components/home/HeroSection.vue"
import FeatureSection from "@/components/home/FeatureSection.vue"
import TemplateShowcase from "@/components/home/TemplateShowcase.vue"
import WorkflowSection from "@/components/home/WorkflowSection.vue"
</script>
<template>
    <main class="flex-1 bg-zinc-50">
      <HeroSection />
      <FeatureSection />
      <TemplateShowcase />
      <WorkflowSection />
    </main>
    <footer class="bg-zinc-50 border-t border-zinc-200 px-4 py-8 sm:px-6 sm:py-10">
      <div class="mx-auto flex max-w-7xl flex-col items-center justify-between gap-5 sm:flex-row">
        <div class="text-center sm:text-left">
          <p class="text-sm font-semibold text-zinc-900">ResumeFlow 简历流</p>
          <p class="mt-1 text-xs text-zinc-500">你的经历，值得更好的表达 · 真 ATS 排版与 AI 协同简历工作台</p>
        </div>
        <nav aria-label="页脚导航" class="flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-xs font-medium text-zinc-600">
          <RouterLink to="/workspace" class="transition-colors hover:text-zinc-950">进入工作区</RouterLink>
          <RouterLink to="/templates" class="transition-colors hover:text-zinc-950">模板中心</RouterLink>
          <RouterLink to="/help" class="transition-colors hover:text-zinc-950">帮助中心</RouterLink>
          <RouterLink to="/login" class="transition-colors hover:text-zinc-950">登录 / 注册</RouterLink>
        </nav>
      </div>
      <div class="mx-auto mt-6 max-w-7xl border-t border-zinc-200/70 pt-4 text-center text-xs text-zinc-400 sm:text-left">
        <span>&copy; 2026 ResumeFlow</span>
      </div>
    </footer>
</template>
