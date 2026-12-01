import { beforeEach, describe, expect, it, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { ref } from "vue"
import WorkspaceHome from "../WorkspaceHome.vue"

const routerPush = vi.fn()
const createResume = vi.fn()
const openCreate = vi.fn()
const writeChatHandoff = vi.fn()
const resetComposer = vi.fn()

vi.mock("vue-router", () => ({
  useRouter: () => ({ push: routerPush }),
  RouterLink: { props: ["to"], template: "<a><slot /></a>" },
}))

vi.mock("@/stores/resume", () => ({
  useResumeStore: () => ({
    resumeList: [{ id: 29, title: "已有简历" }],
    createResume,
  }),
}))

vi.mock("@/composables/useChatModels", () => ({
  useChatModels: () => ({
    selectedKey: ref("deepseek/deepseek-flash"),
    modelChoices: ref([]),
    supportsImages: ref(true),
    load: vi.fn(),
  }),
}))

vi.mock("@/composables/useWorkspaceDrawer", () => ({
  useWorkspaceDrawer: () => ({ openDrawer: vi.fn() }),
}))

vi.mock("@/composables/useWorkspaceCreate", () => ({
  useWorkspaceCreate: () => ({ openCreate }),
}))

vi.mock("@/utils/chatHandoff", () => ({
  writeChatHandoff: (...args: unknown[]) => writeChatHandoff(...args),
}))

vi.mock("@/utils/toast", () => ({ showGlobalToast: vi.fn() }))

const AiComposerStub = {
  name: "AiComposer",
  props: ["loading", "placeholder", "modelChoices", "supportsMultimodal", "showSessionActions", "selectedModelId"],
  emits: ["send", "update:selectedModelId"],
  methods: {
    reset: resetComposer,
  },
  template: `<div class="ai-composer-stub" :data-placeholder="placeholder"><button class="trigger-send" @click="$emit('send', '帮我写一份前端简历', [])">发送</button></div>`,
}

describe("WorkspaceHome", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    createResume.mockResolvedValue({ id: 99 })
  })

  it("首页固定只做新建简历：不展示作用于选择器，也不展示快捷词条", () => {
    const wrapper = mount(WorkspaceHome, {
      global: {
        stubs: {
          BrandLogo: true,
          AiComposer: AiComposerStub,
        },
      },
    })

    const text = wrapper.text()
    expect(text).not.toContain("作用于")
    expect(text).not.toContain("JD 匹配")
    expect(text).not.toContain("简历诊断")
    expect(text).not.toContain("中英双语")
    expect(text).not.toContain("求职简历")
    expect(text).not.toContain("校招 / 实习")
    expect(text).not.toContain("社招跳槽")
    expect(text).not.toContain("项目提炼")
  })

  it("提交提示词时始终静默新建简历并跳转编辑器", async () => {
    const wrapper = mount(WorkspaceHome, {
      global: {
        stubs: {
          BrandLogo: true,
          AiComposer: AiComposerStub,
        },
      },
    })

    await wrapper.find(".trigger-send").trigger("click")
    await flushPromises()

    expect(createResume).toHaveBeenCalledTimes(1)
    expect(createResume).toHaveBeenCalledWith("tech", expect.any(String))
    expect(writeChatHandoff).toHaveBeenCalledWith({
      prompt: "帮我写一份前端简历",
      attachments: [],
      modelKey: "deepseek/deepseek-flash",
    })
    expect(routerPush).toHaveBeenCalledWith("/workspace/99")
  })

  it("空白简历、按岗位起稿、导入已有简历三个入口均触发对应创建流程", async () => {
    const wrapper = mount(WorkspaceHome, {
      global: {
        stubs: {
          BrandLogo: true,
          AiComposer: AiComposerStub,
        },
      },
    })

    const buttons = wrapper.findAll("button")
    await buttons.find((b) => b.text().includes("空白简历"))!.trigger("click")
    await buttons.find((b) => b.text().includes("按岗位起稿"))!.trigger("click")
    await buttons.find((b) => b.text().includes("导入已有简历"))!.trigger("click")

    expect(openCreate).toHaveBeenNthCalledWith(1, "blank")
    expect(openCreate).toHaveBeenNthCalledWith(2, "starter")
    expect(openCreate).toHaveBeenNthCalledWith(3, "import")
  })
})
