<script setup lang="ts">
defineOptions({ inheritAttrs: false })
import {
  SelectRoot,
  SelectTrigger,
  SelectValue,
  SelectIcon,
  SelectPortal,
  SelectContent,
  SelectViewport,
  SelectItem,
  SelectItemText,
  SelectItemIndicator,
} from 'radix-vue'
import { computed } from 'vue'
import { ChevronDown, Check, Image } from 'lucide-vue-next'

const props = defineProps<{
  modelValue?: any
  options?: any[]
  placeholder?: string
  disabled?: boolean
  class?: string
  ghost?: boolean
  size?: 'sm' | 'md'
}>()

const isSm = computed(() => props.size === 'sm')
// 外部显式传了无前缀宽度（如 w-40 / w-auto / !w-[104px]）时不再硬塞 w-full，避免 Tailwind v4 同层覆盖；
// 响应式前缀（如 sm:w-40）仍保留移动端默认 w-full。
const hasCustomWidth = computed(() => /(?:^|\s)!?w-/.test(props.class || ''))

const emit = defineEmits<{
  'update:modelValue': [value: any]
  change: [value: any]
}>()

const getOptionValue = (option: any) => typeof option === 'object' && option !== null ? option.value : option
const getOptionLabel = (option: any) => typeof option === 'object' && option !== null ? option.label : option
const getOptionMeta = (option: any) => typeof option === 'object' && option !== null ? option.meta : ""
const getOptionIcon = (option: any) => typeof option === 'object' && option !== null ? option.icon : ""
const getOptionPrice = (option: any) => typeof option === 'object' && option !== null ? option.price : ""

const getInternalValue = (val: any) => {
  const str = String(val)
  return str === '' ? '__empty__' : str
}

const updateValue = (strVal: string) => {
  const actualStrVal = strVal === '__empty__' ? '' : strVal
  const selectedOption = props.options?.find(o => String(getOptionValue(o)) === actualStrVal)
  const realVal = selectedOption !== undefined ? getOptionValue(selectedOption) : actualStrVal
  emit('update:modelValue', realVal)
  emit('change', realVal)
}
</script>

<template>
  <SelectRoot :model-value="modelValue !== undefined ? getInternalValue(modelValue) : undefined" @update:model-value="updateValue" :disabled="disabled">
    <SelectTrigger 
      v-bind="$attrs"
      class="flex items-center justify-between gap-1.5 whitespace-nowrap rounded-lg ring-offset-white placeholder:text-zinc-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-50 transition-colors"
      :class="[
        hasCustomWidth ? '' : 'w-full',
        isSm ? 'text-[13px]' : 'text-sm',
        ghost
          ? 'h-8 bg-transparent border-none px-2 text-zinc-600 hover:text-zinc-900 data-[state=open]:text-zinc-900 focus:ring-0 focus:outline-none font-medium'
          : [
              isSm ? 'h-8 px-2.5' : 'h-10 px-3',
              'border border-zinc-200 bg-white hover:border-zinc-300 data-[state=open]:border-zinc-900 data-[state=open]:ring-1 data-[state=open]:ring-zinc-900 focus:ring-1 focus:ring-zinc-900',
            ],
        props.class
      ]"
    >
      <SelectValue :placeholder="placeholder" class="truncate" />
      <SelectIcon class="shrink-0">
        <ChevronDown :class="isSm ? 'h-3.5 w-3.5' : 'h-4 w-4'" class="opacity-50" />
      </SelectIcon>
    </SelectTrigger>
    
    <SelectPortal>
      <SelectContent 
        class="wb-anim-popover relative z-popover min-w-[8rem] overflow-visible rounded-xl border border-zinc-200 bg-white text-zinc-950 shadow-wb-dropdown"
        position="popper"
        :side-offset="4"
      >
        <SelectViewport class="p-1">
          <SelectItem 
            v-for="option in options" 
            :key="getInternalValue(getOptionValue(option))" 
            :value="getInternalValue(getOptionValue(option))"
            class="group relative flex w-full cursor-default select-none items-center rounded-md outline-none focus:bg-zinc-100 focus:text-zinc-900 data-[disabled]:pointer-events-none data-[disabled]:opacity-50 transition"
            :class="isSm ? 'gap-2 py-1.5 pl-7 pr-2.5 text-[13px]' : 'gap-3 py-2 pl-8 pr-3 text-sm'"
          >
            <span class="absolute left-2 flex h-3.5 w-3.5 items-center justify-center">
              <SelectItemIndicator>
                <Check :class="isSm ? 'h-3.5 w-3.5' : 'h-4 w-4'" />
              </SelectItemIndicator>
            </span>
            <!-- 价格常显为第二行（不进 SelectItemText，触发器里只显示模型名）；不再用 ⓘ 悬停气泡 -->
            <div class="mr-auto flex min-w-0 flex-col py-0.5">
              <SelectItemText>
                <span class="truncate font-medium text-zinc-800 group-focus:text-zinc-900 transition-colors">{{ getOptionLabel(option) }}</span>
              </SelectItemText>
              <span v-if="getOptionPrice(option)" class="mt-0.5 truncate text-xs text-zinc-400">{{ getOptionPrice(option) }}</span>
            </div>
            <!-- 只标多模态；纯文本是默认能力，不再画图标 -->
            <span
              v-if="getOptionIcon(option) === 'image'"
              role="img"
              class="ml-auto inline-flex shrink-0 items-center justify-end text-zinc-400 group-focus:text-zinc-600 transition-colors"
              aria-label="支持图片输入"
            >
              <Image :class="isSm ? 'h-3.5 w-3.5' : 'h-4 w-4'" stroke-width="1.75" />
            </span>
            <span v-if="getOptionMeta(option)" class="ml-auto shrink-0 text-xs text-zinc-400">{{ getOptionMeta(option) }}</span>
          </SelectItem>
        </SelectViewport>
      </SelectContent>
    </SelectPortal>
  </SelectRoot>

</template>
