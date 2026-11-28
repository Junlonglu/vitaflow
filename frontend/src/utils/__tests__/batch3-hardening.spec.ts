import { describe, expect, it } from "vitest"
import { mount } from "@vue/test-utils"
import { buildSelectedResumeData, diffResume } from "@/utils/aiDiff"
import { localizeAiText, renderMarkdown } from "@/lib/markdown"
import LiveRegion from "@/components/ai/LiveRegion.vue"
import ResumeAiChatPanel from "@/components/ai/ResumeAiChatPanel.vue"
import type { ResumeData } from "@/types/resume"

function makeResume(overrides: Partial<ResumeData> = {}): ResumeData {
  return {
    basics: { name: "张三", title: "前端工程师" },
    summary: { content: "旧简介" },
    education: [],
    skills: [],
    work: [],
    projects: [],
    awards: [],
    custom_sections: [],
    layout: {
      section_order: ["basics", "summary", "education", "skills", "work", "projects", "awards"],
      hidden_sections: [],
      section_titles: {
        basics: "基本信息",
        summary: "个人简介",
        education: "教育经历",
        skills: "专业技能",
        work: "工作经历",
        projects: "项目经历",
        awards: "获奖经历",
      },
    },
    ...overrides,
  }
}

describe("Batch 3 AC-3.1: aiDiff 自定义模块与 layout 合并", () => {
  it("新增自定义模块勾选后正确落库并同步 section_order/section_titles", () => {
    const current = makeResume()
    const next = makeResume({
      custom_sections: [{ id: "custom_certs", title: "专业证书", items: [{ title: "AWS SAA" }] }],
      layout: {
        ...current.layout,
        section_order: [...current.layout.section_order, "custom_certs"],
        section_titles: { ...current.layout.section_titles, custom_certs: "专业证书" },
      },
    })

    const sections = diffResume(current, next)
    const allIds = sections.flatMap((s) => s.changes.map((c) => c.id))
    expect(allIds.length).toBeGreaterThan(0)

    const merged = buildSelectedResumeData(current, next, allIds, sections)
    expect(merged.custom_sections.find((s) => s.id === "custom_certs")).toBeTruthy()
    expect(merged.layout.section_order).toContain("custom_certs")
    expect(merged.layout.section_titles.custom_certs).toBe("专业证书")
  })

  it("拒绝新增自定义模块时不会将其写入结果", () => {
    const current = makeResume()
    const next = makeResume({
      custom_sections: [{ id: "custom_certs", title: "专业证书", items: [{ title: "AWS SAA" }] }],
      layout: {
        ...current.layout,
        section_order: [...current.layout.section_order, "custom_certs"],
        section_titles: { ...current.layout.section_titles, custom_certs: "专业证书" },
      },
    })

    const sections = diffResume(current, next)
    const merged = buildSelectedResumeData(current, next, [], sections)
    expect(merged.custom_sections).toHaveLength(0)
    expect(merged.layout.section_order).not.toContain("custom_certs")
  })
})

describe("Batch 3 AC-3.4 & AC-3.5: LiveRegion 全屏 prop 与 markdown 保护", () => {
  it("LiveRegion fullscreen=false 隐藏全屏按钮，默认展示全屏按钮且能打开全屏遮罩", async () => {
    const hidden = mount(LiveRegion, {
      props: { fullscreen: false },
      slots: { header: "步骤", default: "内容" },
    })
    expect(hidden.find('button[aria-label="全屏查看"]').exists()).toBe(false)
    hidden.unmount()

    const shown = mount(LiveRegion, {
      props: { fullscreen: true },
      slots: { header: "步骤", default: "内容" },
      global: { stubs: { Teleport: true } },
    })
    const btn = shown.find('button[aria-label="全屏查看"]')
    expect(btn.exists()).toBe(true)
    await btn.trigger("click")
    expect(shown.find('button[aria-label="关闭全屏"]').exists()).toBe(true)
    shown.unmount()
  })

  it("localizeAiText 不破坏 URL 与围栏代码块内的字段名", () => {
    const input = [
      "查看 https://github.com/acme/projects/skills/summary 了解详情",
      "```json",
      '{"skills": ["Go"], "projects": []}',
      "```",
      "另外更新了 skills 字段",
    ].join("\n")

    const output = localizeAiText(input)
    expect(output).toContain("https://github.com/acme/projects/skills/summary")
    expect(output).toContain('{"skills": ["Go"], "projects": []}')
    expect(output).toContain("另外更新了 专业技能 字段")

    const html1 = renderMarkdown("测试缓存 **skills**")
    const html2 = renderMarkdown("测试缓存 **skills**")
    expect(html1).toBe(html2)
    expect(html1).toContain("<strong>专业技能</strong>")
  })
})

describe("Batch 3 AC-3.3: ResumeAiChatPanel regenerate 状态复位", () => {
  it("点击重新生成后发送一次 regenerate，随后自动退出重新生成模式", async () => {
    const wrapper = mount(ResumeAiChatPanel, {
      props: {
        messages: [
          { id: 1, role: "user", content: "第一句" },
          { id: 2, role: "assistant", content: "回复一" },
        ],
      },
      global: {
        stubs: {
          Teleport: true,
          AiComposer: {
            template: '<div class="stub-composer"><button class="fire" @click="$emit(\'send\', \'新文案\', [])">send</button></div>',
            methods: {
              setDraft() {},
              reset() {},
            },
          },
        },
      },
    })

    const regenBtn = wrapper.findAll("button").find((button) => button.text().includes("重新生成"))
    expect(regenBtn?.exists()).toBe(true)
    await regenBtn!.trigger("click")
    await wrapper.find("button.fire").trigger("click")
    await wrapper.find("button.fire").trigger("click")

    expect(wrapper.emitted("regenerate")?.length).toBe(1)
    expect(wrapper.emitted("send")?.length).toBe(1)
    wrapper.unmount()
  })
})
