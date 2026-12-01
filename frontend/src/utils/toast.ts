let globalToastTimer: ReturnType<typeof setTimeout> | undefined
let globalToastRemoveTimer: ReturnType<typeof setTimeout> | undefined

/** 退场动画时长，必须和 index.css 里 .wb-toast-out 的 duration 一致 */
const TOAST_OUT_MS = 150

export function showGlobalToast(message: string, type: "success" | "error" = "success", durationMs?: number) {
  let div = document.getElementById("vitaflow-global-toast") as HTMLDivElement
  if (!div) {
    div = document.createElement("div")
    div.id = "vitaflow-global-toast"
    // 固定深墨底白字（不随 zinc-900/white 暗色反转，避免暗色下变成白底低对比图标）
    div.className = "wb-anim-toast fixed z-toast flex w-max max-w-[90vw] cursor-pointer items-center gap-2 rounded-xl bg-[#18181b] px-5 py-3 text-[14px] font-medium text-[#fafafa] shadow-wb-elevated border border-[#2e2e36]"
    div.style.left = "50%"
    div.style.bottom = "2.5rem" // bottom-10
    div.style.transform = "translateX(-50%)"
    div.addEventListener("click", () => {
      if (globalToastTimer) clearTimeout(globalToastTimer)
      if (globalToastRemoveTimer) clearTimeout(globalToastRemoveTimer)
      div?.remove()
    })

    // Add inner HTML structure
    div.innerHTML = `
      <div class="toast-icon shrink-0"></div>
      <span class="break-words"></span>
    `
    document.body.appendChild(div)
  }

  div.setAttribute("role", type === "error" ? "alert" : "status")
  div.setAttribute("aria-live", type === "error" ? "assertive" : "polite")

  const iconContainer = div.querySelector(".toast-icon")
  const span = div.querySelector("span")

  if (iconContainer) {
    if (type === "success") {
      iconContainer.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#34d399"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>`
    } else {
      iconContainer.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#f87171"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>`
    }
  }

  if (span) span.textContent = message

  if (globalToastTimer) clearTimeout(globalToastTimer)
  if (globalToastRemoveTimer) clearTimeout(globalToastRemoveTimer)

  // 连续调用时复用同一个节点，必须重播入场，否则第二条 toast 会直接「跳」出来。
  // 先摘类、强制回流一次，再挂回去。
  div.classList.remove("wb-toast-out", "wb-anim-toast")
  void div.offsetWidth
  div.classList.add("wb-anim-toast")

  const duration = durationMs ?? (type === "error" ? 4500 : 3000)
  globalToastTimer = setTimeout(() => {
    div?.classList.add("wb-toast-out")
    globalToastRemoveTimer = setTimeout(() => {
      div?.remove()
    }, TOAST_OUT_MS)
  }, duration)
}
