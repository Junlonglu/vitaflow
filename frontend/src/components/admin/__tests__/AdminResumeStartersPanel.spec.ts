import { beforeEach, describe, expect, it, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"

import AdminResumeStartersPanel from "@/components/admin/AdminResumeStartersPanel.vue"
import {
  createAdminResumeStarterApi,
  deleteAdminResumeStarterApi,
  getAdminResumeStarterIndustriesApi,
  getAdminResumeStartersApi,
  getAdminTemplatesApi,
  updateAdminResumeStarterApi,
  type AdminResumeStarter,
} from "@/api/admin"
import { showGlobalToast } from "@/utils/toast"

vi.mock("@/api/admin", () => ({
  getAdminResumeStarterIndustriesApi: vi.fn(),
  getAdminResumeStartersApi: vi.fn(),
  getAdminTemplatesApi: vi.fn(),
  createAdminResumeStarterApi: vi.fn(),
  updateAdminResumeStarterApi: vi.fn(),
  deleteAdminResumeStarterApi: vi.fn(),
}))

vi.mock("@/utils/toast", () => ({ showGlobalToast: vi.fn() }))

const INDUSTRIES = [
  { id: "tech", name: "技术", description: "技术研发岗位" },
  { id: "design", name: "设计", description: "设计岗位" },
]

const STARTERS: AdminResumeStarter[] = [
  {
    id: 1,
    starter_id: "frontend",
    industry_id: "tech",
    industry_name: "技术",
    industry_description: "技术研发岗位",
    role_title: "前端工程师",
    role_subtitle: "Web / 小程序",
    default_template_id: "tech",
    template_name: "科技风",
    template_category: "技术",
    keywords: ["Vue", "React", "TypeScript", "CSS", "工程化"],
    focus: ["突出项目", "避免堆砌"],
    content: {
      modules: [
        { key: "summary", title: "个人简介" },
        { key: "skills", title: "专业技能" },
        { key: "work", title: "工作经历" },
        { key: "projects", title: "项目经历" },
      ],
      summary: "资深前端",
      level_variants: { fresh: { summary: "实习" } },
      skills: [{ name: "Vue", keywords: ["前端", "组件"], description: "构建界面" }],
      work: { position: "前端", description: "负责前端", highlights: ["性能优化"] },
      project: { name: "中台", role: "负责人", tech_stack: "Vue", description: "搭建中台", highlights: ["提效"] },
    },
    sort_order: 100,
    is_visible: true,
    create_time: "2026-11-16T09:00:00Z",
    update_time: "2026-11-16T09:00:00Z",
  },
  {
    id: 2,
    starter_id: "pm",
    industry_id: "product",
    industry_name: "产品",
    industry_description: "",
    role_title: "产品经理",
    role_subtitle: "",
    default_template_id: "business",
    template_name: "",
    template_category: "",
    keywords: [],
    focus: [],
    content: { modules: [], skills: [] },
    sort_order: 200,
    is_visible: false,
    create_time: "2026-11-16T10:00:00Z",
    update_time: "2026-11-16T10:00:00Z",
  },
]

function cloneStarters(): AdminResumeStarter[] {
  return STARTERS.map((item) => ({
    ...item,
    keywords: [...item.keywords],
    focus: [...item.focus],
    content: JSON.parse(JSON.stringify(item.content)),
  }))
}

function lastListParams(): Record<string, unknown> | undefined {
  const calls = vi.mocked(getAdminResumeStartersApi).mock.calls
  return calls.length ? calls[calls.length - 1][0] : undefined
}

async function mountPanel() {
  const wrapper = mount(AdminResumeStartersPanel, {
    global: {
      stubs: {
        PaginationFooter: {
          name: "PaginationFooter",
          template: "<div class='pagination-stub' />",
          props: ["page", "total", "pageSize"],
        },
      },
    },
  })
  await flushPromises()
  return wrapper
}

function bodyHasText(text: string) {
  return document.body.textContent?.includes(text) === true
}

function fieldByLabel(labelText: string): HTMLInputElement | HTMLTextAreaElement {
  const labels = Array.from(document.body.querySelectorAll("label"))
  const label = labels.find((el) => el.textContent?.trim() === labelText)
  if (!label) throw new Error(`未找到标签：${labelText}`)
  const control = label.parentElement?.querySelector("input, textarea") as
    | HTMLInputElement
    | HTMLTextAreaElement
    | null
  if (!control) throw new Error(`标签「${labelText}」下未找到输入控件`)
  return control
}

function fieldByPlaceholder(placeholder: string): HTMLInputElement | HTMLTextAreaElement {
  const control = document.body.querySelector(
    `input[placeholder="${placeholder}"], textarea[placeholder="${placeholder}"]`,
  ) as HTMLInputElement | HTMLTextAreaElement | null
  if (!control) throw new Error(`未找到 placeholder 为「${placeholder}」的控件`)
  return control
}

async function setFieldValue(control: HTMLInputElement | HTMLTextAreaElement, value: string) {
  control.value = value
  control.dispatchEvent(new Event("input", { bubbles: true }))
  control.dispatchEvent(new Event("change", { bubbles: true }))
  await flushPromises()
}

async function clickBodyButton(text: string) {
  const buttons = Array.from(document.body.querySelectorAll("button"))
  const btn = buttons.find((item) => item.textContent?.trim() === text)
  if (!btn) throw new Error(`弹窗中未找到按钮：${text}`)
  btn.click()
  await flushPromises()
}

describe("AdminResumeStartersPanel", () => {
  beforeEach(() => {
    document.body.innerHTML = ""
    vi.mocked(showGlobalToast).mockClear()
    vi.mocked(getAdminResumeStarterIndustriesApi).mockReset().mockResolvedValue(INDUSTRIES as never)
    vi.mocked(getAdminResumeStartersApi).mockReset().mockResolvedValue({ items: cloneStarters(), total: 2, page: 1, page_size: 10 } as never)
    vi.mocked(getAdminTemplatesApi).mockReset().mockResolvedValue({ items: [{ name: "科技风", category: "技术", template_id: "tech" }], total: 1, page: 1, page_size: 100 } as never)
    vi.mocked(createAdminResumeStarterApi).mockReset().mockResolvedValue({ ...STARTERS[0], starter_id: "new" } as never)
    vi.mocked(updateAdminResumeStarterApi).mockReset().mockResolvedValue({ ...STARTERS[0] } as never)
    vi.mocked(deleteAdminResumeStarterApi).mockReset().mockResolvedValue(undefined as never)
  })

  it("挂载即拉第一页并渲染岗位行与模块/关键词摘要", async () => {
    const wrapper = await mountPanel()

    expect(vi.mocked(getAdminResumeStartersApi).mock.calls[0][0]).toMatchObject({ page: 1, page_size: 10 })
    const text = wrapper.text()
    expect(text).toContain("前端工程师")
    expect(text).toContain("Web / 小程序")
    expect(text).toContain("技术")
    expect(text).toContain("个人简介、专业技能 等 4 个")
    expect(text).toContain("Vue / React / TypeScript / CSS +1")
    // 没有模块的第二行应显示占位，而不是崩溃。
    expect(text).toContain("未配置")
  })

  it("关键字回车与行业下拉各自映射为接口参数并回到第 1 页", async () => {
    const wrapper = await mountPanel()
    const input = wrapper.find("input[placeholder='搜索行业、岗位或 ID']")
    await input.setValue("React")
    await input.trigger("keyup.enter")
    await flushPromises()
    expect(lastListParams()).toMatchObject({ page: 1, keyword: "React" })

    const select = wrapper.findAllComponents({ name: "Select" })[0]
    select.vm.$emit("update:modelValue", "tech")
    select.vm.$emit("change", "tech")
    await flushPromises()
    expect(lastListParams()).toMatchObject({ page: 1, industry_id: "tech" })
  })

  it("查询按钮沿用当前筛选条件重查", async () => {
    const wrapper = await mountPanel()
    const buttons = wrapper.findAll("button")
    const queryButton = buttons.find((item) => item.text() === "查询")
    expect(queryButton).toBeDefined()
    await queryButton!.trigger("click")
    await flushPromises()
    expect(vi.mocked(getAdminResumeStartersApi).mock.calls.length).toBeGreaterThan(1)
  })

  it("新增弹窗默认取首个行业并预置排序", async () => {
    const wrapper = await mountPanel()
    const addButton = wrapper.findAll("button").find((item) => item.text().includes("新增岗位预设"))
    await addButton!.trigger("click")
    await flushPromises()

    expect(bodyHasText("新增岗位预设")).toBe(true)
    expect(fieldByLabel("行业 ID").value).toBe("tech")
    expect(fieldByLabel("行业名称").value).toBe("技术")
    expect(fieldByLabel("排序").value).toBe("102") // total(2) + 100
  })

  it("编辑回填：模块/技能/JSON 互转，关键字按行拼接", async () => {
    const wrapper = await mountPanel()
    const editButtons = wrapper.findAll("tbody button").filter((btn) => btn.text().trim() === "编辑")
    await editButtons[0].trigger("click")
    await flushPromises()

    expect(fieldByLabel("生成模块").value).toBe("summary|个人简介\nskills|专业技能\nwork|工作经历\nprojects|项目经历")
    expect(fieldByLabel("岗位关键词").value).toBe("Vue\nReact\nTypeScript\nCSS\n工程化")
    expect(fieldByLabel("专业技能").value).toContain("Vue | 前端, 组件 | 构建界面")
    expect(fieldByLabel("经验阶段配置 JSON").value).toContain('"fresh"')
    expect(fieldByPlaceholder("职位名称").value).toBe("前端")
    expect(fieldByPlaceholder("项目名称").value).toBe("中台")
  })

  it("保存新增：文本拆分/JSON 解析正确，新行插到列表头部", async () => {
    vi.mocked(createAdminResumeStarterApi).mockResolvedValueOnce({
      ...STARTERS[0],
      starter_id: "new",
      role_title: "测试岗位",
    } as never)
    const wrapper = await mountPanel()
    const addButton = wrapper.findAll("button").find((item) => item.text().includes("新增岗位预设"))
    await addButton!.trigger("click")
    await flushPromises()

    await setFieldValue(fieldByLabel("岗位名称"), "测试岗位")
    await setFieldValue(fieldByLabel("岗位预设 ID"), "custom-id")
    await setFieldValue(fieldByLabel("岗位关键词"), "甲, 乙\n丙")
    await setFieldValue(fieldByLabel("生成模块"), "summary|简介\nskills|技能")
    await setFieldValue(fieldByLabel("经验阶段配置 JSON"), '{"junior":{"summary":"初级"}}')
    await clickBodyButton("保存")

    const payload = vi.mocked(createAdminResumeStarterApi).mock.calls[0][0]
    expect(payload).toMatchObject({ starter_id: "custom-id", role_title: "测试岗位" })
    expect(payload.keywords).toEqual(["甲", "乙", "丙"])
    expect(payload.content!.modules).toEqual([
      { key: "summary", title: "简介" },
      { key: "skills", title: "技能" },
    ])
    expect(payload.content!.level_variants).toEqual({ junior: { summary: "初级" } })
    expect(wrapper.findAll("tbody tr")[0].text()).toContain("测试岗位")
    expect(showGlobalToast).toHaveBeenCalledWith("岗位预设已创建")
  })

  it("编辑走更新接口并就地改写目标行", async () => {
    const wrapper = await mountPanel()
    const editButtons = wrapper.findAll("tbody button").filter((btn) => btn.text().trim() === "编辑")
    await editButtons[0].trigger("click")
    await flushPromises()

    await setFieldValue(fieldByLabel("岗位名称"), "高级前端")
    // 接口回显被改字段，面板会把它并回原行。
    vi.mocked(updateAdminResumeStarterApi).mockResolvedValueOnce({ ...STARTERS[0], role_title: "高级前端" } as never)
    await clickBodyButton("保存")

    expect(vi.mocked(updateAdminResumeStarterApi).mock.calls[0][0]).toBe("frontend")
    expect(vi.mocked(createAdminResumeStarterApi).mock.calls.length).toBe(0)
    expect(wrapper.findAll("tbody tr")[0].text()).toContain("高级前端")
    expect(showGlobalToast).toHaveBeenCalledWith("岗位预设已保存")
  })

  it("保存失败时弹窗保持打开且不改列表", async () => {
    vi.mocked(createAdminResumeStarterApi).mockRejectedValueOnce(new Error("网络中断"))
    const wrapper = await mountPanel()
    const addButton = wrapper.findAll("button").find((item) => item.text().includes("新增岗位预设"))
    await addButton!.trigger("click")
    await flushPromises()
    await clickBodyButton("保存")

    expect(bodyHasText("新增岗位预设")).toBe(true)
    expect(wrapper.findAll("tbody tr")).toHaveLength(2)
    expect(showGlobalToast).toHaveBeenCalledWith("网络中断", "error")
  })

  it("经验阶段 JSON 非对象时抛错且不落库", async () => {
    const wrapper = await mountPanel()
    const addButton = wrapper.findAll("button").find((item) => item.text().includes("新增岗位预设"))
    await addButton!.trigger("click")
    await flushPromises()
    await setFieldValue(fieldByLabel("经验阶段配置 JSON"), "[1,2,3]")
    await clickBodyButton("保存")

    expect(vi.mocked(createAdminResumeStarterApi).mock.calls.length).toBe(0)
    expect(showGlobalToast).toHaveBeenCalledWith(expect.any(String), "error")
  })

  it("删除确认后从列表移除并提示", async () => {
    const wrapper = await mountPanel()
    const deleteButtons = wrapper.findAll("tbody button").filter((btn) => btn.text().trim() === "删除")
    await deleteButtons[0].trigger("click")
    await flushPromises()

    expect(bodyHasText("确认删除岗位预设？")).toBe(true)
    // ConfirmDialog 默认确认按钮文案为「删除」，它在 teleport 到 body 末尾的弹窗内
    const confirmButtons = Array.from(document.body.querySelectorAll("button")).filter(
      (item) => item.textContent?.trim() === "删除",
    )
    expect(confirmButtons.length).toBeGreaterThan(0)
    confirmButtons[confirmButtons.length - 1].click()
    await flushPromises()

    expect(vi.mocked(deleteAdminResumeStarterApi).mock.calls[0][0]).toBe("frontend")
    expect(wrapper.findAll("tbody tr")).toHaveLength(1)
    expect(wrapper.text()).not.toContain("前端工程师")
    expect(showGlobalToast).toHaveBeenCalledWith("岗位预设已删除")
  })

  it("列表失败时展示错误条", async () => {
    vi.mocked(getAdminResumeStartersApi).mockRejectedValueOnce(new Error("列表接口 500"))
    const wrapper = await mountPanel()
    expect(wrapper.text()).toContain("列表接口 500")
  })
})
