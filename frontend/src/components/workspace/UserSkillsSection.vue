<script setup lang="ts">
import { computed, ref } from "vue"
import { FileText, FileUp, FolderUp, LoaderCircle, Pencil, Plus, Trash2, Upload } from "lucide-vue-next"
import AppDialog from "@/components/ui/dialog/AppDialog.vue"
import ConfirmDialog from "@/components/ui/dialog/ConfirmDialog.vue"
import Button from "@/components/ui/button/Button.vue"
import Switch from "@/components/ui/switch/Switch.vue"
import { errorMessage } from "@/utils/errorText"
import { showGlobalToast } from "@/utils/toast"
import {
  createUserSkillApi,
  deleteUserSkillApi,
  importUserSkillApi,
  importUserSkillPackageApi,
  updateUserSkillApi,
  type SkillPackageResult,
  type UserSkill,
  type UserSkillInput,
} from "@/api/userAi"

const MAX_SKILL_INSTRUCTIONS = 8000
const SKILL_TEMPLATE_SNIPPET = `## 目标
帮助求职者用 STAR 法则重写工作和项目经历，并突出可量化结果。

## 规则
1. 保留所有真实公司、职位和时间线，不虚构未提及的数据。
2. 每条重点 bullet 控制在 1-2 句，优先以强动词开头。
3. 如缺少关键指标，优先提出具体追问而不是猜测数字。`

const skills = defineModel<UserSkill[]>({ required: true })

const skillDialogOpen = ref(false)
const editingSkill = ref<UserSkill | null>(null)
const skillForm = ref<UserSkillInput>({ name: "", description: "", instructions: "", enabled: true })
const skillSaving = ref(false)
const deleteSkillTarget = ref<UserSkill | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const folderInputRef = ref<HTMLInputElement | null>(null)
const importing = ref(false)
const showSkillFormatTip = ref(false)

const activeSkillCount = computed(() => skills.value.filter((item) => item.enabled).length)

function openSkillDialog(skill: UserSkill | null = null) {
  editingSkill.value = skill
  skillForm.value = skill
    ? { name: skill.name, description: skill.description, instructions: skill.instructions, enabled: skill.enabled }
    : { name: "", description: "", instructions: "", enabled: true }
  skillDialogOpen.value = true
}

async function saveSkill() {
  if (!skillForm.value.name.trim() || !skillForm.value.instructions.trim()) {
    showGlobalToast("请填写技能名称与指令内容", "error")
    return
  }
  if (skillForm.value.instructions.trim().length > MAX_SKILL_INSTRUCTIONS) {
    showGlobalToast(`技能指令不能超过 ${MAX_SKILL_INSTRUCTIONS} 字`, "error")
    return
  }
  skillSaving.value = true
  try {
    const payload = {
      ...skillForm.value,
      name: skillForm.value.name.trim(),
      description: skillForm.value.description.trim(),
      instructions: skillForm.value.instructions.trim(),
    }
    if (editingSkill.value) {
      const updated = await updateUserSkillApi(editingSkill.value.id, payload)
      skills.value = skills.value.map((item) => (item.id === updated.id ? updated : item))
    } else {
      const created = await createUserSkillApi(payload)
      skills.value = [created, ...skills.value]
    }
    skillDialogOpen.value = false
    showGlobalToast(editingSkill.value ? "技能已更新" : "技能已创建")
  } catch (error) {
    showGlobalToast(errorMessage(error, "保存技能失败"), "error")
  } finally {
    skillSaving.value = false
  }
}

async function toggleSkill(skill: UserSkill, enabled: boolean) {
  try {
    const updated = await updateUserSkillApi(skill.id, { enabled })
    skills.value = skills.value.map((item) => (item.id === updated.id ? updated : item))
  } catch (error) {
    showGlobalToast(errorMessage(error, "切换状态失败"), "error")
  }
}

async function removeSkill() {
  const target = deleteSkillTarget.value
  if (!target) return
  try {
    await deleteUserSkillApi(target.id)
    skills.value = skills.value.filter((item) => item.id !== target.id)
    showGlobalToast("技能已删除")
  } catch (error) {
    showGlobalToast(errorMessage(error, "删除失败"), "error")
  } finally {
    deleteSkillTarget.value = null
  }
}

function applyPackageResult(result: SkillPackageResult) {
  skills.value = [...result.items, ...skills.value]
  const notes = [...result.warnings, ...result.skipped.slice(0, 3)]
  showGlobalToast(
    result.total ? `已导入 ${result.total} 个技能${notes.length ? `（${notes[0]}）` : ""}` : "没有可导入的技能",
    result.total ? "success" : "error",
  )
}

async function handleSkillFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  importing.value = true
  try {
    if (file.name.toLowerCase().endsWith(".zip")) {
      applyPackageResult(await importUserSkillPackageApi(file))
    } else {
      const created = await importUserSkillApi(file)
      skills.value = [created, ...skills.value]
      showGlobalToast(`已导入技能「${created.name}」`)
    }
  } catch (error) {
    showGlobalToast(errorMessage(error, "导入失败"), "error")
  } finally {
    importing.value = false
    input.value = ""
  }
}

async function handleSkillFolder(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files || [])
  if (!files.length) return
  importing.value = true
  try {
    applyPackageResult(await importUserSkillPackageApi(undefined, files))
  } catch (error) {
    showGlobalToast(errorMessage(error, "导入失败"), "error")
  } finally {
    importing.value = false
    input.value = ""
  }
}
</script>

<template>
  <div>
    <section class="mt-4 rounded-xl border border-zinc-200 bg-white p-5 sm:p-6">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex min-w-0 items-center gap-2">
          <FileUp class="h-4 w-4 shrink-0 text-zinc-400" />
          <h2 class="text-[15px] font-medium text-zinc-900">自定义技能</h2>
          <span class="ml-1 text-[12px] text-zinc-400">{{ activeSkillCount }} / {{ skills.length }} 启用</span>
        </div>
        <div class="flex shrink-0 flex-wrap items-center gap-2">
          <input ref="fileInputRef" type="file" accept=".md,.markdown,.txt,.zip" class="hidden" aria-label="上传技能文件" @change="handleSkillFile" />
          <input ref="folderInputRef" type="file" webkitdirectory multiple class="hidden" aria-label="上传技能文件夹" @change="handleSkillFolder" />
          <Button size="sm" variant="outline" :disabled="importing" @click="fileInputRef?.click()">
            <Upload v-if="!importing" class="h-3.5 w-3.5" />
            <LoaderCircle v-else class="h-3.5 w-3.5 animate-spin" />
            上传文件 / ZIP
          </Button>
          <Button size="sm" variant="outline" :disabled="importing" @click="folderInputRef?.click()">
            <FolderUp class="h-3.5 w-3.5" />
            上传文件夹
          </Button>
          <Button size="sm" @click="openSkillDialog()">
            <Plus class="h-3.5 w-3.5" />
            新建
          </Button>
        </div>
      </div>
      <div class="mt-2 flex flex-wrap items-center justify-between gap-2">
        <p class="text-[13px] leading-relaxed text-zinc-500">
          启用后在每轮对话中追加给 Agent；支持单个 Markdown/TXT 文件或包含 <code class="rounded bg-zinc-100 px-1 py-0.5 font-mono text-xs text-zinc-700">SKILL.md</code> 的 ZIP / 文件夹。
        </p>
        <button
          type="button"
          class="inline-flex items-center gap-1 text-xs font-medium text-zinc-500 transition-colors hover:text-zinc-900"
          @click="showSkillFormatTip = !showSkillFormatTip"
        >
          <FileText class="h-3.5 w-3.5" />
          {{ showSkillFormatTip ? "收起格式示例" : "查看 SKILL.md 示例" }}
        </button>
      </div>
      <pre
        v-if="showSkillFormatTip"
        class="mt-2.5 overflow-x-auto rounded-lg border border-zinc-200 bg-zinc-50 p-3 font-mono text-xs leading-relaxed text-zinc-600"
      >---
name: 量化成果改写
description: 用 STAR 法则补充可核验的数据指标
---
1. 保留真实公司与时间线，不编造业务数据。
2. 每条项目成果尽量补充规模、耗时或转化率指标。</pre>

      <div v-if="!skills.length" class="mt-5 rounded-xl border border-dashed border-zinc-200 px-4 py-10 text-center">
        <p class="text-[13px] text-zinc-500">还没有自定义技能</p>
      </div>

      <ul v-else class="mt-4 divide-y divide-zinc-100 border-t border-zinc-100">
        <li v-for="item in skills" :key="item.id" class="flex items-center gap-3 py-3">
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <span class="truncate text-[13px] font-medium" :class="item.enabled ? 'text-zinc-900' : 'text-zinc-400'">{{ item.name }}</span>
              <span v-if="item.source !== 'manual'" class="shrink-0 text-xs text-zinc-400">{{ item.source === "package" ? "技能包导入" : "文件导入" }}</span>
            </div>
            <p class="mt-0.5 truncate text-[12px] text-zinc-500">{{ item.description || item.instructions }}</p>
          </div>
          <Switch :model-value="item.enabled" :aria-label="`${item.enabled ? '停用' : '启用'}技能 ${item.name}`" @update:model-value="(value) => toggleSkill(item, value)" />
          <button type="button" class="grid h-8 w-8 place-items-center rounded-lg text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-900" :aria-label="`编辑技能 ${item.name}`" @click="openSkillDialog(item)">
            <Pencil class="h-3.5 w-3.5" />
          </button>
          <button type="button" class="grid h-8 w-8 place-items-center rounded-lg text-zinc-400 transition-colors hover:bg-red-50 hover:text-red-600" :aria-label="`删除技能 ${item.name}`" @click="deleteSkillTarget = item">
            <Trash2 class="h-3.5 w-3.5" />
          </button>
        </li>
      </ul>
    </section>

    <AppDialog :open="skillDialogOpen" :title="editingSkill ? '编辑技能' : '新建技能'" max-width-class="max-w-xl" @update:open="(value) => (skillDialogOpen = value)">
      <div class="space-y-4">
        <label class="block">
          <span class="mb-1.5 block text-[12px] font-medium text-zinc-700">名称</span>
          <input v-model="skillForm.name" type="text" placeholder="例如 量化成果" aria-label="技能名称" class="h-9 w-full rounded-lg border border-zinc-200 px-3 text-[13px] outline-none focus:border-zinc-500" />
        </label>
        <label class="block">
          <span class="mb-1.5 block text-[12px] font-medium text-zinc-700">用途说明（可选）</span>
          <input v-model="skillForm.description" type="text" placeholder="一句话描述这个技能做什么" aria-label="技能描述" class="h-9 w-full rounded-lg border border-zinc-200 px-3 text-[13px] outline-none focus:border-zinc-500" />
        </label>
        <label class="block">
          <span class="mb-1.5 flex items-center justify-between gap-2 text-[12px] font-medium text-zinc-700">
            <span>指令内容</span>
            <span class="flex items-center gap-2 font-normal">
              <button
                type="button"
                class="text-xs text-zinc-500 underline-offset-2 transition-colors hover:text-zinc-900 hover:underline"
                @click.prevent="skillForm.instructions = skillForm.instructions.trim() ? `${skillForm.instructions.trim()}\n\n${SKILL_TEMPLATE_SNIPPET}` : SKILL_TEMPLATE_SNIPPET"
              >
                插入示例模板
              </button>
              <span
                class="tabular-nums text-xs"
                :class="skillForm.instructions.length > MAX_SKILL_INSTRUCTIONS ? 'font-medium text-red-600' : skillForm.instructions.length >= 7000 ? 'text-amber-600' : 'text-zinc-400'"
              >
                {{ skillForm.instructions.length }} / {{ MAX_SKILL_INSTRUCTIONS }}
              </span>
            </span>
          </span>
          <textarea v-model="skillForm.instructions" rows="8" :maxlength="MAX_SKILL_INSTRUCTIONS" placeholder="用 Markdown 写清楚规则，例如：每条工作经历都补充一个可核验的数字…" aria-label="技能指令内容" class="w-full resize-y rounded-lg border border-zinc-200 px-3 py-2 text-[13px] leading-relaxed outline-none focus:border-zinc-500"></textarea>
        </label>
        <label class="flex items-center gap-2 text-[13px] text-zinc-700">
          <Switch :model-value="skillForm.enabled" aria-label="启用该技能" @update:model-value="(value) => (skillForm.enabled = value)" />
          创建后立即启用
        </label>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button size="sm" variant="outline" @click="skillDialogOpen = false">取消</Button>
          <Button size="sm" :disabled="skillSaving" @click="saveSkill">
            <LoaderCircle v-if="skillSaving" class="h-3.5 w-3.5 animate-spin" />
            保存
          </Button>
        </div>
      </template>
    </AppDialog>

    <ConfirmDialog
      :open="deleteSkillTarget !== null"
      title="删除这个技能？"
      :description="`「${deleteSkillTarget?.name || ''}」将从所有对话中移除，此操作不可撤销。`"
      confirm-text="删除"
      @update:open="(value) => { if (!value) deleteSkillTarget = null }"
      @confirm="removeSkill"
    />
  </div>
</template>
