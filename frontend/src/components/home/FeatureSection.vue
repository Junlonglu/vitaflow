<script setup lang="ts">
import { BookOpen, FileCheck2, History, KeyRound, Share2, Sparkles } from "lucide-vue-next"

const features = [
  {
    icon: Sparkles,
    title: "Flow Agent 逐条审阅",
    desc: "内置诊断、JD 匹配、经历重写与双语翻译；所有改动先对比再勾选微调，严守真实事实不编造数字。"
  },
  {
    icon: BookOpen,
    title: "原子信息库复用",
    desc: "沉淀个人资料、项目与技能片段，新建简历自动带入真实信息，面向不同岗位一键组合导入。"
  },
  {
    icon: FileCheck2,
    title: "真 ATS 多页 PDF",
    desc: "12 款精选版式支持 HTML 实时与 PDF 精确双预览，原生分页零重复文本层，并支持一键适配一页。"
  },
  {
    icon: KeyRound,
    title: "BYOK 自带模型 0 点数",
    desc: "支持接入自己的 OpenAI / DeepSeek / 通义千问等兼容 API，密钥加密托管，对话优化不消耗平台点数。"
  },
  {
    icon: History,
    title: "版本快照随时回滚",
    desc: "每次 AI 采纳与恢复前自动留存快照，支持可视化对比历史版本差异并一键回退，彻底告别丢稿。"
  },
  {
    icon: Share2,
    title: "全格式导入与脱敏分享",
    desc: "支持 PDF（含扫描件）、Word 文本框、图片与免费 JSON 备份回填；在线分享可隐藏敏感联系方式。"
  }
]
</script>

<template>
  <section class="bg-white py-12 sm:py-28 overflow-hidden">
    <div class="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
      <div class="mx-auto max-w-2xl text-center">
        <h2 class="text-xl sm:text-4xl font-medium tracking-tight text-zinc-900">不止是排版工具，更是可控的简历协同工作台</h2>
        <p class="mt-3 sm:mt-4 text-sm sm:text-lg text-zinc-500 font-normal">从经历沉淀、岗位定向改写到真 ATS PDF 投递，每个环节都透明、可审阅、可回滚。</p>
      </div>
      <div class="mx-auto mt-8 sm:mt-16 lg:mt-20 lg:max-w-none">
        <div class="grid max-w-none grid-cols-2 gap-3 sm:gap-6 lg:grid-cols-3">
          <div v-for="feature in features" :key="feature.title" class="group relative flex flex-col items-start justify-start text-left p-4 sm:p-7 rounded-2xl bg-white ring-1 ring-zinc-200/70 hover:ring-zinc-300 transition duration-150">
            <div class="mb-3 sm:mb-5 flex h-10 w-10 sm:h-12 sm:w-12 items-center justify-center rounded-xl bg-zinc-50 border border-zinc-100 transition-transform duration-100 group-hover:scale-105">
              <component :is="feature.icon" class="h-5 w-5 text-zinc-700 transition-colors duration-100 group-hover:text-zinc-900" />
            </div>
            <h3 class="text-sm sm:text-base font-semibold text-zinc-900 tracking-tight">{{ feature.title }}</h3>
            <p class="mt-1.5 sm:mt-2.5 text-xs sm:text-sm text-zinc-500 leading-relaxed font-normal">{{ feature.desc }}</p>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
