<script setup lang="ts">
import { RouterLink } from "vue-router"
import { ArrowRight } from "lucide-vue-next"
import { ref } from "vue"

const resumeCardRef = ref<HTMLElement | null>(null)
const mousePos = ref({ x: -1000, y: -1000 })
const isHovering = ref(false)

const handleMouseMove = (e: MouseEvent) => {
  if (!resumeCardRef.value) return
  const rect = resumeCardRef.value.getBoundingClientRect()
  mousePos.value = {
    x: e.clientX - rect.left,
    y: e.clientY - rect.top
  }
}
</script>

<template>
  <section class="relative overflow-hidden bg-zinc-50 px-4 sm:px-6 py-8 sm:py-20 min-h-[calc(100vh-4rem)] flex items-center">
    <div class="mx-auto w-full max-w-7xl">
      <!-- Desktop Layout -->
      <div class="hidden lg:grid lg:grid-cols-2 gap-12 items-center">
        <!-- Text Content -->
        <div class="max-w-2xl animate-fade-in-up">
          <h1 class="text-5xl lg:text-7xl font-medium tracking-tight text-zinc-900 leading-[1.1]">
            你的经历，<br />值得更好的表达。
          </h1>
          <p class="mt-6 text-lg text-zinc-500 leading-relaxed max-w-xl">
            内置 Flow Agent 逐条审阅台、原子信息库与真 ATS 多页 PDF 排版。每条改写可控可撤回，支持自带模型（BYOK）零点数接入。
          </p>
          <div class="mt-10 flex gap-4 items-center">
            <RouterLink to="/workspace" class="inline-flex h-12 items-center justify-center rounded-full bg-wb-primary px-8 text-sm font-medium text-white transition-transform duration-100 hover:scale-105 hover:bg-wb-primary-hover focus:outline-none focus:ring-2 focus:ring-zinc-900 focus:ring-offset-2 !text-white">
              开始创建 <ArrowRight class="ml-2 h-4 w-4 text-white" />
            </RouterLink>
            <RouterLink to="/templates" class="inline-flex h-12 items-center justify-center rounded-full border border-zinc-200 bg-white px-8 text-sm font-medium text-zinc-900 transition-colors hover:bg-wb-hover focus:outline-none focus:ring-2 focus:ring-zinc-200 focus:ring-offset-2">
              查看模板
            </RouterLink>
          </div>
          <div class="mt-7 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-zinc-500">
            <span>Flow Agent 逐条审阅</span>
            <span class="text-zinc-300">/</span>
            <span>原子信息库复用</span>
            <span class="text-zinc-300">/</span>
            <span>BYOK 自带模型 0 点数</span>
            <span class="text-zinc-300">/</span>
            <span>真 ATS PDF 分页</span>
          </div>
        </div>
        
        <!-- Big Resume Display -->
        <div class="relative mx-auto w-full lg:max-w-[380px] perspective-1000">
          
          <!-- Ambient Background Glow -->
          <div class="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[120%] h-[120%] bg-gradient-to-tr from-zinc-200 via-zinc-100 to-zinc-300 rounded-full blur-3xl opacity-70 pointer-events-none"></div>

          <!-- Background Card 2 (Bottom layer) -->
          <div class="absolute inset-0 aspect-[210/297] w-full rounded-md bg-white/40 border border-white/50 backdrop-blur-sm" style="transform: rotateY(-12deg) rotateX(2deg) translateZ(-80px) translateX(40px) translateY(20px);"></div>
          
          <!-- Background Card 1 (Middle layer) -->
          <div class="absolute inset-0 aspect-[210/297] w-full rounded-md bg-white/60 border border-white/70 backdrop-blur-md" style="transform: rotateY(-10deg) rotateX(3deg) translateZ(-40px) translateX(20px) translateY(10px);"></div>

          <!-- Main Resume Card -->
          <div 
            ref="resumeCardRef"
            @mousemove="handleMouseMove"
            @mouseenter="isHovering = true"
            @mouseleave="isHovering = false"
            class="resume-card group relative aspect-[210/297] w-full rounded-md bg-white shadow-[0_20px_50px_rgba(0,0,0,0.1)] transition-transform duration-1000 ease-out border border-zinc-100 z-base overflow-hidden cursor-crosshair"
          >
            <!-- Base Mockup Layer -->
            <div class="absolute inset-0 p-10 pointer-events-none">
              <!-- decorative header -->
            <div class="border-b border-zinc-200 pb-6 mb-6">
              <div class="h-8 w-1/3 rounded-sm bg-zinc-800"></div>
              <div class="mt-4 flex gap-4">
                <div class="h-3 w-24 rounded-sm bg-zinc-200"></div>
                <div class="h-3 w-32 rounded-sm bg-zinc-200"></div>
              </div>
            </div>
            
            <div class="space-y-8">
              <!-- section -->
              <div>
                <div class="h-4 w-20 rounded-sm bg-zinc-900 mb-4"></div>
                <div class="space-y-3">
                  <div class="h-3 w-full rounded-sm bg-zinc-100"></div>
                  <div class="h-3 w-5/6 rounded-sm bg-zinc-100"></div>
                  <div class="h-3 w-4/6 rounded-sm bg-zinc-100"></div>
                </div>
              </div>
              <!-- section -->
              <div>
                <div class="h-4 w-24 rounded-sm bg-zinc-900 mb-4"></div>
                <div class="space-y-6">
                  <div>
                    <div class="flex justify-between mb-3">
                      <div class="h-3 w-1/3 rounded-sm bg-zinc-300"></div>
                      <div class="h-3 w-16 rounded-sm bg-zinc-200"></div>
                    </div>
                    <div class="space-y-2">
                      <div class="h-2 w-full rounded-sm bg-zinc-100"></div>
                      <div class="h-2 w-full rounded-sm bg-zinc-100"></div>
                      <div class="h-2 w-3/4 rounded-sm bg-zinc-100"></div>
                    </div>
                  </div>
                  <div>
                    <div class="flex justify-between mb-3">
                      <div class="h-3 w-2/5 rounded-sm bg-zinc-300"></div>
                      <div class="h-3 w-16 rounded-sm bg-zinc-200"></div>
                    </div>
                    <div class="space-y-2">
                      <div class="h-2 w-full rounded-sm bg-zinc-100"></div>
                      <div class="h-2 w-4/5 rounded-sm bg-zinc-100"></div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            </div>
            
            <!-- Interaction Hint -->
            <div 
              class="absolute bottom-6 left-1/2 -translate-x-1/2 z-sticky transition duration-150 pointer-events-none flex flex-col items-center gap-1.5"
              :class="isHovering ? 'opacity-0 translate-y-2' : 'opacity-40'"
            >
              <span class="text-[9px] font-mono tracking-[0.4em] text-zinc-900 uppercase font-bold ml-[0.4em]">Hover</span>
            </div>
            
            <!-- Spotlight/Reveal Layer (Real Resume) -->
            <div 
              class="absolute inset-0 bg-white z-raised pointer-events-none transition-opacity duration-150"
              :style="{
                clipPath: `circle(90px at ${mousePos.x}px ${mousePos.y}px)`,
                opacity: isHovering ? 1 : 0
              }"
            >
              <div class="p-8 h-full w-full">
                <div class="border-b-2 border-zinc-900 pb-2.5 mb-2.5">
                  <h1 class="text-2xl font-bold text-zinc-900 tracking-tight">林知行</h1>
                  <div class="text-zinc-600 text-[10px] mt-1 flex gap-2">
                    <span>北京</span>
                    <span>|</span>
                    <span>linzhixing@resumeflow.demo</span>
                    <span>|</span>
                    <span>AI 应用与全栈工程师</span>
                  </div>
                </div>
                <div class="space-y-3.5">
                  <section>
                    <h2 class="text-xs font-bold text-zinc-900 mb-1.5 border-b border-zinc-200 pb-0.5">教育经历</h2>
                    <div class="flex justify-between text-[9px] font-bold text-zinc-800 mt-1">
                      <span>华东理工大学 · 软件工程（本科）</span>
                      <span>2020.09 - 2024.06</span>
                    </div>
                  </section>
                  <section>
                    <h2 class="text-xs font-bold text-zinc-900 mb-1.5 border-b border-zinc-200 pb-0.5">专业技能</h2>
                    <ul class="list-disc list-inside text-[9px] text-zinc-700 space-y-0.5">
                      <li>精通 Python / FastAPI 与 TypeScript / Vue 3，具备高可用前后端全栈交付经验。</li>
                      <li>熟悉 Agent 工具编排、结构化输出校验、多模态解析与提示词评测闭环设计。</li>
                      <li>掌握 MySQL 索引调优、Redis 缓存锁及 RAG 语义检索链路性能分析。</li>
                    </ul>
                  </section>
                  <section>
                    <h2 class="text-xs font-bold text-zinc-900 mb-1.5 border-b border-zinc-200 pb-0.5">工作与项目经历</h2>
                    <div class="mb-2">
                      <div class="flex justify-between text-[9px] font-bold text-zinc-800">
                        <span>星帆科技 · AI 应用研发工程师</span>
                        <span>2024.07 - 至今</span>
                      </div>
                      <ul class="list-disc list-inside text-[9px] text-zinc-700 mt-0.5 space-y-0.5">
                        <li>主导智能文档协同工作台重构，落地逐条 Diff 审阅台与事实守卫校验链路。</li>
                        <li>重构多页 PDF 渲染管道为原生分页流，消除重复文本层并提升 ATS 解析通过率。</li>
                        <li>搭建多模型路由与 BYOK 接入体系，支撑日均万级任务稳定流式响应。</li>
                      </ul>
                    </div>
                    <div>
                      <div class="flex justify-between text-[9px] font-bold text-zinc-800">
                        <span>启明实验室 · 后端研发实习生</span>
                        <span>2023.11 - 2024.05</span>
                      </div>
                      <ul class="list-disc list-inside text-[9px] text-zinc-700 mt-0.5 space-y-0.5">
                        <li>设计企业知识库混合检索服务，将长文档问答首字延迟降低 42%。</li>
                        <li>建设自动化接口回归测试集与可观测性看板，缩短版本上线排查耗时。</li>
                      </ul>
                    </div>
                  </section>
                </div>
              </div>
            </div>
          </div>
          
          <!-- Typographic AI Label -->
          <div class="absolute -top-6 -right-6 animate-fade-in-up z-raised float-anim delay-200">
            <div class="rounded bg-zinc-900 px-4 py-2 border border-zinc-800 flex items-center justify-center">
              <span class="text-[10px] font-mono tracking-[0.22em] text-zinc-100 uppercase font-bold">Flow Agent</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Mobile / Tablet Dedicated Immersive Layout -->
      <div class="lg:hidden w-full relative py-12">
        <div class="relative mx-auto w-full max-w-[320px] sm:max-w-[380px] perspective-1000 -translate-x-3 sm:-translate-x-4">
          
          <!-- Ambient Background Glow -->
          <div class="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[115%] h-[115%] bg-gradient-to-tr from-zinc-200 via-zinc-100 to-zinc-300 rounded-full blur-2xl opacity-70 pointer-events-none"></div>

          <!-- Background Card 2 (Bottom layer) -->
          <div class="absolute inset-0 aspect-[210/297] w-full rounded-2xl bg-white/40 border border-white/50 backdrop-blur-sm" style="transform: rotateY(-12deg) rotateX(2deg) translateZ(-80px) translateX(25px) translateY(15px);"></div>
          
          <!-- Background Card 1 (Middle layer) -->
          <div class="absolute inset-0 aspect-[210/297] w-full rounded-2xl bg-white/60 border border-white/70 backdrop-blur-md" style="transform: rotateY(-10deg) rotateX(3deg) translateZ(-40px) translateX(12px) translateY(8px);"></div>

          <!-- Main Resume Card Backdrop (PC style mockup) -->
          <div class="resume-card relative aspect-[210/297] w-full rounded-2xl bg-white shadow-[0_20px_50px_rgba(0,0,0,0.1)] border border-zinc-100 overflow-hidden z-base">
            <!-- Base Mockup Layer -->
            <div class="absolute inset-0 p-6 sm:p-8 pointer-events-none opacity-40">
              <!-- decorative header -->
              <div class="border-b border-zinc-200 pb-5 mb-5">
                <div class="h-6 w-1/3 rounded-sm bg-zinc-800"></div>
                <div class="mt-3 flex gap-3">
                  <div class="h-2 w-20 rounded-sm bg-zinc-200"></div>
                  <div class="h-2 w-28 rounded-sm bg-zinc-200"></div>
                </div>
              </div>
              
              <div class="space-y-6">
                <div>
                  <div class="h-3 w-16 rounded-sm bg-zinc-900 mb-3"></div>
                  <div class="space-y-2">
                    <div class="h-2 w-full rounded-sm bg-zinc-100"></div>
                    <div class="h-2 w-5/6 rounded-sm bg-zinc-100"></div>
                    <div class="h-2 w-4/6 rounded-sm bg-zinc-100"></div>
                  </div>
                </div>
                <div>
                  <div class="h-3 w-20 rounded-sm bg-zinc-900 mb-3"></div>
                  <div class="space-y-4">
                    <div>
                      <div class="flex justify-between mb-2">
                        <div class="h-2 w-1/3 rounded-sm bg-zinc-300"></div>
                        <div class="h-2 w-12 rounded-sm bg-zinc-200"></div>
                      </div>
                      <div class="space-y-1.5">
                        <div class="h-1.5 w-full rounded-sm bg-zinc-100"></div>
                        <div class="h-1.5 w-full rounded-sm bg-zinc-100"></div>
                        <div class="h-1.5 w-3/4 rounded-sm bg-zinc-100"></div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- Crisp Elegant Glassmorphic Content Card (Seamless overlay) -->
            <div class="absolute inset-0 z-raised flex flex-col justify-center items-center p-6 text-center bg-white/80 backdrop-blur-[6px]">
              <!-- AI Badge -->
              <div class="mb-5 rounded-full bg-zinc-100 px-3.5 py-1 border border-zinc-200 flex items-center justify-center animate-fade-in-up">
                <span class="text-[10px] font-mono tracking-[0.2em] text-zinc-600 uppercase font-bold">Flow Agent</span>
              </div>

              <!-- Main Titles -->
              <h1 class="text-3xl sm:text-4xl font-semibold tracking-tight text-zinc-900 leading-[1.2] mb-3 animate-fade-in-up">
                你的经历，<br />值得更好的表达。
              </h1>
              
              <p class="text-xs sm:text-sm text-zinc-500 leading-relaxed mb-8 font-normal max-w-[260px] sm:max-w-xs animate-fade-in-up">
                Flow Agent 逐条审阅、原子信息库复用、BYOK 零点数接入与真 ATS 多页 PDF 排版。
              </p>

              <!-- Call to Actions -->
              <div class="flex flex-col w-full gap-3 max-w-[220px] animate-fade-in-up">
                <RouterLink to="/workspace" class="w-full inline-flex h-11 items-center justify-center rounded-full bg-zinc-900 px-6 text-xs font-medium text-white active:scale-95 transition !text-white">
                  开始创建 <ArrowRight class="ml-2 h-4 w-4 text-white" />
                </RouterLink>
                <RouterLink to="/templates" class="w-full inline-flex h-11 items-center justify-center rounded-full border border-zinc-200 bg-white px-6 text-xs font-medium text-zinc-900 active:scale-95 transition hover:bg-wb-hover">
                  查看模板
                </RouterLink>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.perspective-1000 {
  perspective: 1000px;
}
.resume-card {
  transform: rotateY(-8deg) rotateX(4deg) translateZ(0);
  animation: float 6s ease-in-out infinite;
}
.resume-card:hover {
  transform: rotateY(0deg) rotateX(0deg) translateZ(0);
}
@keyframes float {
  0% { transform: rotateY(-8deg) rotateX(4deg) translateY(0px); }
  50% { transform: rotateY(-8deg) rotateX(4deg) translateY(-15px); }
  100% { transform: rotateY(-8deg) rotateX(4deg) translateY(0px); }
}
.float-anim {
  animation: float-simple 5s ease-in-out infinite;
}
@keyframes float-simple {
  0% { transform: translateY(0px); }
  50% { transform: translateY(-10px); }
  100% { transform: translateY(0px); }
}
.animate-fade-in-up {
  opacity: 0;
  animation: fadeInUp 0.8s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}
@keyframes fadeInUp {
  from {
    opacity: 0;
    transform: translateY(30px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
</style>
