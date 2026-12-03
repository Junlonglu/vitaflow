import { defineComponent } from "vue"
import { flushPromises, mount } from "@vue/test-utils"
import { describe, expect, it, vi } from "vitest"
import AdminListCard from "../AdminListCard.vue"
import { useAdminPagedList } from "@/composables/useAdminPagedList"

describe("AdminListCard pagination single-request contract", () => {
  it("emits only one page change and one page-size change per user interaction", async () => {
    const onPage = vi.fn()
    const onPageSize = vi.fn()

    const wrapper = mount(AdminListCard, {
      props: {
        loading: false,
        empty: false,
        page: 1,
        total: 100,
        pageSize: 20,
        "onUpdate:page": onPage,
        "onUpdate:pageSize": onPageSize,
      },
      slots: {
        default: "<table><tbody><tr><td>row</td></tr></tbody></table>",
      },
    })

    // 点击桌面端「下一页」按钮
    const nextButtons = wrapper.findAll("button").filter((btn) => btn.text().trim() === "下一页")
    expect(nextButtons.length).toBeGreaterThan(0)
    await nextButtons[0].trigger("click")

    expect(onPage).toHaveBeenCalledTimes(1)
    expect(onPage).toHaveBeenCalledWith(2)
    expect(wrapper.emitted("change")).toBeUndefined()

    // 触发每页条数切换（真实 PaginationFooter 会同时发 update:pageSize + change）
    const footer = wrapper.findComponent({ name: "PaginationFooter" })
    expect(footer.exists()).toBe(true)
    const select = footer.findComponent({ name: "Select" })
    expect(select.exists()).toBe(true)
    select.vm.$emit("update:modelValue", 50)
    await wrapper.vm.$nextTick()

    expect(onPageSize).toHaveBeenCalledTimes(1)
    expect(onPageSize).toHaveBeenCalledWith(50)
    // pageSize 变更不得额外触发 update:page
    expect(onPage).toHaveBeenCalledTimes(1)
  })

  it("useAdminPagedList keeps loading true during beforeFirstLoad and recovers if it rejects", async () => {
    const fetchPage = vi.fn().mockResolvedValue({ items: [{ id: 1 }], total: 1, page: 1, page_size: 20 })
    let rejectPreload!: (err: Error) => void
    const beforeFirstLoad = vi.fn(
      () =>
        new Promise<void>((_resolve, reject) => {
          rejectPreload = reject
        }),
    )

    let state!: ReturnType<typeof useAdminPagedList<{ id: number }>>
    const Host = defineComponent({
      setup() {
        state = useAdminPagedList({
          fetchPage,
          errorFallback: "加载失败",
          beforeFirstLoad,
        })
        return () => null
      },
    })

    mount(Host)
    // beforeFirstLoad 期间应保持 loading=true，避免闪现空态
    expect(state.loading.value).toBe(true)
    expect(fetchPage).not.toHaveBeenCalled()

    rejectPreload(new Error("options failed"))
    await flushPromises()

    expect(fetchPage).toHaveBeenCalledTimes(1)
    expect(state.loading.value).toBe(false)
    expect(state.data.value.items).toEqual([{ id: 1 }])
  })
})
