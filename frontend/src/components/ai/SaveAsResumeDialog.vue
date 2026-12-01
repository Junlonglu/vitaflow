<script setup lang="ts">
import { ref, watch } from "vue"
import Button from "@/components/ui/button/Button.vue"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"
import { RESUME_TITLE_MAX } from "@/types/resume"

/** JD 匹配优化的「另存为新简历」对话框：先复制原简历再把方案写入副本，当前简历不受影响。 */
const props = defineProps<{
  open: boolean
  defaultTitle: string
  loading?: boolean
}>()

const emit = defineEmits<{
  close: []
  confirm: [title: string]
}>()

const title = ref("")

watch(
  () => props.open,
  (open) => {
    if (open) title.value = props.defaultTitle
  },
)

function confirm() {
  if (props.loading || !title.value.trim()) return
  emit("confirm", title.value.trim())
}
</script>

<template>
  <AppDialog
    :open="open"
    title="另存为新简历"
    description="将本次 JD 匹配修改写入一份全新简历副本，原简历保持不变。"
    max-width-class="max-w-md"
    body-class="px-6 py-5"
    footer-class="flex items-center justify-end gap-2 border-t border-zinc-100 bg-zinc-50/70 px-6 py-3.5"
    @update:open="(value) => !value && !loading && emit('close')"
  >
    <label class="block text-xs font-medium text-zinc-600" for="save-as-title">新简历标题</label>
    <input
      id="save-as-title"
      v-model="title"
      type="text"
      :maxlength="RESUME_TITLE_MAX"
      :disabled="loading"
      class="mt-1.5 h-10 w-full rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-800 outline-none transition focus:border-zinc-900 focus:ring-1 focus:ring-zinc-900"
      placeholder="输入新简历标题"
      @keydown.enter="confirm"
    />
    <template #footer>
      <Button type="button" size="sm" variant="outline" class="h-9 px-4 text-xs" :disabled="loading" @click="emit('close')">取消</Button>
      <Button type="button" size="sm" class="h-9 px-4 text-xs" :disabled="loading || !title.trim()" @click="confirm">
        {{ loading ? "保存中..." : "另存并打开" }}
      </Button>
    </template>
  </AppDialog>
</template>
