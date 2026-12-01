<script setup lang="ts">
import { RouterLink } from "vue-router"
import { ArrowRight } from "lucide-vue-next"

const steps = [
  {
    title: "导入或沉淀经历",
    desc: "支持 PDF / Word 文本框 / 扫描件与免费 JSON 备份，或存入信息库跨简历复用",
  },
  {
    title: "Flow Agent 逐条打磨",
    desc: "用 /诊断、/JD匹配 逐条勾选微调，支持另存岗位专属版本与自动快照回滚",
  },
  {
    title: "精确预览与投递",
    desc: "切换 PDF 精确预览、一键适配一页，导出零重复文本层 PDF 或脱敏分享链",
  },
]
</script>

<template>
  <section class="bg-white py-12 border-t border-zinc-100 sm:py-28">
    <div class="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 text-center">
      <h2 class="text-xl font-medium tracking-tight text-zinc-900 sm:text-4xl">三步打造可面试追问的投递级简历</h2>

      <div class="mt-8 sm:mt-16">
        <div class="mx-auto grid max-w-4xl grid-cols-1 gap-6 sm:grid-cols-3 sm:gap-10">
          <div v-for="(item, index) in steps" :key="item.title" class="group flex flex-col items-center">
            <div class="flex h-11 w-11 sm:h-14 sm:w-14 items-center justify-center rounded-xl border border-zinc-200 bg-zinc-50 text-base sm:text-lg font-semibold text-zinc-900 mb-3 sm:mb-5 transition-colors duration-100 group-hover:bg-zinc-100 group-hover:border-zinc-300">
              {{ index + 1 }}
            </div>
            <span class="text-sm sm:text-base font-semibold text-zinc-900">{{ item.title }}</span>
            <p class="mt-1.5 max-w-[260px] text-xs sm:text-sm leading-relaxed text-zinc-500">{{ item.desc }}</p>
          </div>
        </div>
      </div>

      <div class="mt-10 sm:mt-16 flex flex-wrap items-center justify-center gap-3">
        <RouterLink to="/workspace" class="inline-flex h-11 sm:h-12 items-center justify-center rounded-full bg-wb-primary px-8 text-xs sm:text-sm font-medium !text-white transition-colors duration-100 hover:bg-wb-primary-hover focus:outline-none focus:ring-2 focus:ring-zinc-900 focus:ring-offset-2">
          立即免费创建
          <ArrowRight class="w-4 h-4 ml-2 text-white" />
        </RouterLink>
        <RouterLink to="/help" class="inline-flex h-11 sm:h-12 items-center justify-center rounded-full border border-zinc-200 bg-white px-7 text-xs sm:text-sm font-medium text-zinc-700 transition-colors hover:bg-wb-hover hover:text-zinc-950">
          查阅使用指南
        </RouterLink>
      </div>
    </div>
  </section>
</template>
