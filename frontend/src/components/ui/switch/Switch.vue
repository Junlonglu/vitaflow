<script setup lang="ts">
defineProps<{ modelValue: boolean }>()
defineEmits<{ "update:modelValue": [value: boolean] }>()
</script>
<template>
  <button
    type="button"
    role="switch"
    :aria-checked="modelValue"
    class="relative h-6 w-11 rounded-full transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-900 focus-visible:ring-offset-2"
    :class="modelValue ? 'bg-zinc-900' : 'bg-zinc-300'"
    @click="$emit('update:modelValue', !modelValue)"
  >
    <span class="absolute top-1 h-4 w-4 rounded-full bg-white transition" :class="modelValue ? 'left-6' : 'left-1'" />
  </button>
</template>
