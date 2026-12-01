<script setup lang="ts">
import { onMounted, onUnmounted, watch } from "vue"
import { useRoute } from "vue-router"
import WorkspaceSidebar from "@/components/layout/WorkspaceSidebar.vue"
import { useWorkspaceDrawer } from "@/composables/useWorkspaceDrawer"
import { createDialogHandle } from "@/components/ui/dialog/dialogState"

const route = useRoute()
const { drawerOpen, closeDrawer } = useWorkspaceDrawer()
const drawerDialog = createDialogHandle()

// 点了另一份简历 / 另一条对话就会换路由，抽屉该收起（同简历内切会话由侧栏自己关）。
watch(
  () => route.fullPath,
  () => closeDrawer(),
)

// 抽屉开着时通过共享引用计数锁住背后滚动，不覆盖已打开弹窗的滚动锁。
watch(
  drawerOpen,
  (open) => {
    if (open) drawerDialog.open()
    else drawerDialog.close()
  },
  { immediate: true },
)

function handleKeydown(event: KeyboardEvent) {
  if (event.key === "Escape" && drawerOpen.value && drawerDialog.isTop()) {
    event.preventDefault()
    closeDrawer()
  }
}

// 从窄屏拖宽到桌面断点时抽屉状态要被清掉，否则侧栏会带着遮罩残留。
function handleBreakpoint() {
  if (window.innerWidth >= 768 && drawerOpen.value) closeDrawer()
}

onMounted(() => {
  window.addEventListener("keydown", handleKeydown)
  window.addEventListener("resize", handleBreakpoint)
})

onUnmounted(() => {
  window.removeEventListener("keydown", handleKeydown)
  window.removeEventListener("resize", handleBreakpoint)
  drawerDialog.dispose()
})
</script>

<template>
  <div class="flex h-dvh w-full overflow-hidden bg-white">
    <WorkspaceSidebar />

    <!-- 移动端抽屉遮罩 -->
    <Transition name="ws-drawer">
      <div v-if="drawerOpen" class="fixed inset-0 z-scrim bg-wb-scrim/35 backdrop-blur-[1px] md:hidden" @click="closeDrawer"></div>
    </Transition>

    <div class="relative flex min-w-0 flex-1 overflow-hidden">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.ws-drawer-enter-active,
.ws-drawer-leave-active {
  transition: opacity 0.18s ease;
}
.ws-drawer-enter-from,
.ws-drawer-leave-to {
  opacity: 0;
}
</style>
