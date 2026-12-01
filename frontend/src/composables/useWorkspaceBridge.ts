import { ref } from "vue"
import { showGlobalToast } from "@/utils/toast"

/**
 * 工作区外壳与编辑器之间的桥接：侧栏切换简历前，需要先把编辑器里
 * 防抖未落库的改动刷掉。编辑器在挂载时注册 flushSave，卸载时注销。
 */
type FlushHandler = () => Promise<void>

const flushHandler = ref<FlushHandler | null>(null)

export function useWorkspaceBridge() {
  function registerFlushSave(handler: FlushHandler) {
    flushHandler.value = handler
  }

  function clearFlushSave(handler?: FlushHandler) {
    if (!handler || flushHandler.value === handler) flushHandler.value = null
  }

  /** 保存失败时显式提醒用户，不再静默吞错导致改动悄无声息丢失。 */
  async function flushSave() {
    if (!flushHandler.value) return
    try {
      await flushHandler.value()
    } catch {
      showGlobalToast("离开前自动保存失败，请确认网络或返回检查最近修改", "error")
    }
  }

  return { registerFlushSave, clearFlushSave, flushSave }
}
