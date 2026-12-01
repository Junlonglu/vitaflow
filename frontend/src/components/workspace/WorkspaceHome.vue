<script setup lang="ts">
import { computed, onMounted, ref } from "vue"
import { useRouter } from "vue-router"
import { Briefcase, ChevronRight, FileUp, PanelLeft, Sparkles } from "lucide-vue-next"
import BrandLogo from "@/components/common/BrandLogo.vue"
import AiComposer from "@/components/ai/AiComposer.vue"
import { useResumeStore } from "@/stores/resume"
import { useChatModels } from "@/composables/useChatModels"
import { useWorkspaceDrawer } from "@/composables/useWorkspaceDrawer"
import { useWorkspaceCreate, type CreateEntry } from "@/composables/useWorkspaceCreate"
import { writeChatHandoff } from "@/utils/chatHandoff"
import { newRequestId } from "@/utils/requestId"
import { showGlobalToast } from "@/utils/toast"
import type { AiChatAttachment } from "@/api/ai"

const router = useRouter()
const store = useResumeStore()
const { openDrawer } = useWorkspaceDrawer()
const { openCreate } = useWorkspaceCreate()
// 和编辑器共用一套模型选择：首页选的模型，进编辑器后还是它。
const { selectedKey, modelChoices, supportsImages, load: loadChatModels } = useChatModels()

const composerRef = ref<InstanceType<typeof AiComposer> | null>(null)
const busy = ref(false)
// 首页固定只做「新建简历」：失败重试复用同一个幂等键，避免在列表里多出一份空简历。
const createRequestId = ref("")

const selectedModelId = computed({
  get: () => selectedKey.value,
  set: (value: string | number | null) => {
    selectedKey.value = value == null || value === "" ? null : String(value)
  },
})

onMounted(() => {
  void loadChatModels()
})

function startCreate(entry: CreateEntry) {
  openCreate(entry)
}

interface QuickCreateAction {
  entry: CreateEntry
  label: string
  desc: string
  icon: typeof Sparkles
}

const createActions: QuickCreateAction[] = [
  { entry: "blank", label: "空白简历", desc: "自选版式，从零自由填写", icon: Sparkles },
  { entry: "starter", label: "按岗位起稿", desc: "行业岗位范例，改完即投", icon: Briefcase },
  { entry: "import", label: "导入已有简历", desc: "PDF / Word / 图片 / JSON", icon: FileUp },
]

/**
 * 首页提交固定静默新建一份简历，再通过 sessionStorage 一次性交接给编辑器继续生成。
 * 编辑器读完即删，避免刷新重发或 URL 携带冗长正文。
 */
async function submit(content: string, attachments: AiChatAttachment[]) {
  const text = content.trim()
  if (busy.value || (!text && !attachments.length)) return
  if (attachments.length && !supportsImages.value) {
    showGlobalToast("当前选择的模型不支持图片输入，请切换模型后再试", "error")
    return
  }

  busy.value = true
  createRequestId.value = createRequestId.value || newRequestId()
  try {
    const created = (await store.createResume("tech", createRequestId.value)) as { id: number }
    createRequestId.value = ""
    writeChatHandoff({ prompt: text, attachments, modelKey: selectedKey.value })
    composerRef.value?.reset()
    await router.push(`/workspace/${created.id}`)
  } catch {
    showGlobalToast("创建简历失败，请重试", "error")
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="thin-scrollbar flex h-full min-w-0 flex-1 overflow-y-auto px-6 py-8">
    <div class="m-auto w-full max-w-[800px]">
      <div class="mb-6 flex items-center justify-between md:hidden">
        <div class="flex items-center gap-1">
          <button
            type="button"
            class="-ml-1.5 grid h-8 w-8 place-items-center rounded-lg text-zinc-500 transition-colors hover:bg-wb-hover hover:text-zinc-900"
            aria-label="打开侧栏"
            @click="openDrawer"
          >
            <PanelLeft class="h-4 w-4" />
          </button>
          <BrandLogo size="sm" />
        </div>
        <RouterLink to="/workspace/resumes" class="select-none text-[13px] font-medium text-zinc-600">全部简历</RouterLink>
      </div>

      <h1 class="text-[24px] font-semibold tracking-tight text-zinc-900 sm:text-[30px]">ResumeFlow，帮你写好一份简历</h1>

      <AiComposer
        ref="composerRef"
        v-model:selected-model-id="selectedModelId"
        class="mt-6"
        :loading="busy"
        :model-choices="modelChoices"
        :supports-multimodal="supportsImages"
        :show-session-actions="false"
        placeholder="例如：帮我写一份面向字节跳动后端实习的简历，我在校做过两个分布式项目……"
        @send="submit"
      />

      <div class="mt-6 flex items-center gap-3 text-xs text-zinc-400">
        <div class="h-px flex-1 bg-zinc-200/70"></div>
        <span>或直接开始</span>
        <div class="h-px flex-1 bg-zinc-200/70"></div>
      </div>

      <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <button
          v-for="action in createActions"
          :key="action.entry"
          type="button"
          class="group flex items-center gap-3 rounded-xl border border-zinc-200 bg-white px-4 py-3 text-left transition-colors hover:border-zinc-300 hover:bg-wb-hover"
          @click="startCreate(action.entry)"
        >
          <component :is="action.icon" class="h-4 w-4 shrink-0 text-zinc-400 transition-colors group-hover:text-zinc-700" stroke-width="1.75" />
          <div class="min-w-0 flex-1">
            <p class="truncate text-sm font-medium text-zinc-900">{{ action.label }}</p>
            <p class="mt-0.5 truncate text-xs text-zinc-500">{{ action.desc }}</p>
          </div>
          <ChevronRight class="h-3.5 w-3.5 shrink-0 text-zinc-300 transition-colors group-hover:text-zinc-500" stroke-width="1.75" />
        </button>
      </div>
    </div>
  </div>
</template>
