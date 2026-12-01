<script setup lang="ts">
import { onMounted, ref } from "vue"
import { RouterLink } from "vue-router"
import { listTemplatesApi, type TemplateItem } from "@/api/template"
import TemplatePreview from "@/components/templates/TemplatePreview.vue"

const templates = ref<TemplateItem[]>([])
const loading = ref(true)
const loadError = ref("")

async function load() {
  loading.value = true
  loadError.value = ""
  try {
    templates.value = await listTemplatesApi()
  } catch {
    loadError.value = "模板预览加载失败，可前往模板中心查看全部模板"
  } finally {
    loading.value = false
  }
}

onMounted(() => void load())
</script>

<template>
  <section class="bg-zinc-50 py-12 sm:py-32 border-t border-zinc-100">
    <div class="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
      <div class="mx-auto max-w-2xl text-center mb-8 sm:mb-16">
        <h2 class="text-xl font-medium tracking-tight text-zinc-900 sm:text-4xl">精心打磨的极简模板</h2>
        <p class="mt-3 sm:mt-4 text-sm sm:text-lg text-zinc-500">抛弃花哨，专注于排版的黄金分割。完美兼容各大厂 ATS 系统解析。</p>
      </div>

      <div v-if="loading" class="grid grid-cols-2 gap-3.5 sm:gap-8 lg:grid-cols-4">
        <div v-for="i in 4" :key="i" class="rounded-3xl bg-white p-2 sm:p-2.5 ring-1 ring-zinc-200/70">
          <div class="aspect-[1/1.1] w-full animate-pulse rounded-2xl bg-zinc-100"></div>
          <div class="mt-4 mb-2 h-4 w-24 animate-pulse rounded bg-zinc-100 mx-2"></div>
        </div>
      </div>

      <div v-else-if="loadError" class="rounded-xl border border-zinc-200 bg-white px-6 py-10 text-center text-sm text-zinc-500">
        <p>{{ loadError }}</p>
        <div class="mt-4 flex justify-center gap-3">
          <button type="button" class="rounded-lg border border-zinc-200 px-4 py-2 text-xs font-medium text-zinc-700 hover:bg-wb-hover" @click="load">重试</button>
          <RouterLink to="/templates" class="rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800">前往模板中心</RouterLink>
        </div>
      </div>

      <div v-else class="grid grid-cols-2 gap-3.5 sm:gap-8 lg:grid-cols-4">
        <RouterLink
          v-for="item in templates.slice(0, 4)"
          :key="item.template_id"
          :to="{ path: '/templates', query: { template: item.template_id } }"
          class="group relative block rounded-3xl bg-white p-2 sm:p-2.5 ring-1 ring-zinc-200/70 transition duration-150 hover:ring-zinc-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-900"
        >
          <div class="relative w-full aspect-[1/1.1] overflow-hidden rounded-2xl bg-zinc-50 pointer-events-none border border-zinc-100/80">
            <div class="absolute inset-x-0 top-0 w-full transform transition-transform duration-150 ease-out group-hover:scale-[1.05]">
              <TemplatePreview :html="item.preview_html" />
            </div>
            <!-- Soft fade at bottom -->
            <div class="absolute inset-x-0 bottom-0 h-16 sm:h-24 bg-gradient-to-t from-zinc-50 via-zinc-50/80 to-transparent pointer-events-none"></div>
          </div>
          <div class="mt-3 sm:mt-5 mb-1 sm:mb-2 flex items-center justify-between px-2 sm:px-3">
            <div class="text-xs sm:text-base font-medium tracking-tight text-zinc-900 truncate mr-1">{{ item.name }}</div>
            <span class="shrink-0 inline-flex items-center rounded-full bg-zinc-100 px-2 sm:px-2.5 py-0.5 sm:py-1 text-xs font-semibold text-zinc-600 transition-colors group-hover:bg-zinc-900 group-hover:text-white uppercase tracking-wider">
              {{ item.category }}
            </span>
          </div>
        </RouterLink>
      </div>
    </div>
  </section>
</template>
