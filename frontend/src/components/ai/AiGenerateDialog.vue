<script setup lang="ts">
import { ref, watch } from "vue"
import Button from "@/components/ui/button/Button.vue"
import AiLoading from "./AiLoading.vue"
import { showGlobalToast } from "@/utils/toast"

const props = defineProps<{
  loading?: boolean
  streamText?: string
  initialTargetPosition?: string
  initialPersonalInfo?: string
  initialStyle?: string
}>()
const emit = defineEmits<{ generate: [payload: any] }>()
const form = ref({
  target_position: "",
  personal_info: "",
  style: "技术型",
  language: "zh-CN",
})

watch(
  () => [props.initialTargetPosition, props.initialPersonalInfo, props.initialStyle],
  ([targetPosition, personalInfo, style]) => {
    form.value.target_position = String(targetPosition || "")
    form.value.personal_info = String(personalInfo || "")
    form.value.style = String(style || "技术型")
  },
  { immediate: true },
)

function submit() {
  if (!form.value.target_position.trim()) {
    showGlobalToast("请输入目标职位", "error")
    return
  }
  if (!form.value.personal_info.trim()) {
    showGlobalToast("请输入个人基础信息", "error")
    return
  }
  // 后端按完整 payload 估算 token 并预扣点数；之前把同一份 personal_info 复制填进
  // education/projects/work/awards 四个字段，会导致 ~5 倍重复扣费与模型账单浪费。
  emit("generate", {
    target_position: form.value.target_position,
    basics: { title: form.value.target_position },
    style: form.value.style,
    language: form.value.language,
    personal_info: form.value.personal_info,
  })
}
</script>
<template>
  <div class="flex flex-col h-full">
    <div v-if="loading" class="flex flex-col h-full justify-center">
      <AiLoading title="正在建立个人档案" description="AI 正在提取你的个人信息，并按岗位生成结构化简历。" :stream-text="streamText" />
    </div>
    <div v-else class="flex flex-col gap-5 h-full">
      <div class="flex flex-col gap-1.5">
        <label class="text-[13px] font-medium text-zinc-700 shrink-0">目标职位</label>
        <input v-model="form.target_position" placeholder="例如：Java 后端开发工程师、产品经理..." class="h-11 w-full rounded-lg border border-zinc-200 bg-zinc-50/80 px-3.5 text-sm font-medium text-zinc-800 placeholder:text-zinc-400 transition-colors focus:border-zinc-900 focus:bg-white outline-none" />
      </div>
      <div class="flex flex-col gap-1.5 flex-1 min-h-0">
        <label class="text-[13px] font-medium text-zinc-700 shrink-0">个人信息</label>
        <div class="flex-1 min-h-[300px] relative rounded-lg border border-zinc-200 bg-zinc-50/80 transition-colors focus-within:border-zinc-900 focus-within:bg-white overflow-hidden">
          <textarea v-model="form.personal_info" placeholder="把姓名、学历、技能、项目、经历、奖项等信息写在这里" class="absolute inset-0 h-full w-full resize-none border-0 bg-transparent p-4 text-sm leading-relaxed text-zinc-800 placeholder:text-zinc-400 outline-none thin-scrollbar" style="box-shadow: none;" />
        </div>
      </div>
      <div class="flex flex-col gap-4 pt-1">
        <div class="flex items-center justify-between">
          <label class="text-[13px] font-medium text-zinc-700">简历语言</label>
          <div class="flex rounded-lg bg-zinc-100 p-1">
            <button
              type="button"
              class="rounded-md px-3 py-1.5 text-xs font-medium transition-colors"
              :class="form.language === 'zh-CN' ? 'bg-white text-zinc-900 dark:bg-zinc-200' : 'text-zinc-500 hover:text-zinc-900'"
              @click="form.language = 'zh-CN'"
            >
              中文
            </button>
            <button
              type="button"
              class="rounded-md px-3 py-1.5 text-xs font-medium transition-colors"
              :class="form.language === 'en' ? 'bg-white text-zinc-900 dark:bg-zinc-200' : 'text-zinc-500 hover:text-zinc-900'"
              @click="form.language = 'en'"
            >
              English
            </button>
          </div>
        </div>
        <Button class="h-11 w-full rounded-lg text-sm font-medium" @click="submit">
          生成并创建简历
        </Button>
      </div>
    </div>
  </div>
</template>
