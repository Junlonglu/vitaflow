import { beforeEach, describe, expect, it, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import AdminObservabilityPanel from "../AdminObservabilityPanel.vue"

const adminApi = vi.hoisted(() => ({
  getAdminMetricsApi: vi.fn(),
  getAdminReconciliationApi: vi.fn(),
  runAdminSweepApi: vi.fn(),
}))

vi.mock("@/api/admin", () => adminApi)
vi.mock("@/utils/toast", () => ({ showGlobalToast: vi.fn() }))

function makeMetrics(active = 0) {
  return {
    runtime: {
      db_pool: { size: 10, checkedout: 1, overflow: 0, wait: { p95_ms: 0.2 } },
      threads: { available: true, borrowed: 1, total: 40, idle: 39 },
      pdf: { active, waiting: 0, wait: { p95_ms: 0 } },
    },
    tasks: {
      pending: { total: 0, overdue: 0, no_lease: 0, longest_seconds: 0 },
      turns: { turns: 10, delivered: 10, success_rate: 100 },
    },
    maintenance: null,
  }
}

function makeReconciliation(hours: number, total: number) {
  return {
    healthy: true,
    window: { hours },
    unhealthy: {},
    turns: { summary: { total }, rows: [] },
    balance: { mismatched: 0, users: [] },
    missing_billing: { total: 0, items: [] },
    delivered_unbilled: { total: 0, items: [] },
  }
}

describe("AdminObservabilityPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it("emits loading-change while fetching and ignores stale out-of-order responses", async () => {
    let resolveFirstMetrics!: (v: unknown) => void
    let resolveFirstRecon!: (v: unknown) => void

    adminApi.getAdminMetricsApi
      .mockImplementationOnce(() => new Promise((r) => { resolveFirstMetrics = r }))
      .mockResolvedValueOnce(makeMetrics(2))
    adminApi.getAdminReconciliationApi
      .mockImplementationOnce(() => new Promise((r) => { resolveFirstRecon = r }))
      .mockResolvedValueOnce(makeReconciliation(24, 99))

    const wrapper = mount(AdminObservabilityPanel, {
      props: { refreshToken: 0 },
      global: {
        stubs: {
          Select: true,
          DashboardCard: { props: ["title"], template: "<div><slot /></div>" },
        },
      },
    })

    // First load started -> emits true
    expect(wrapper.emitted("loading-change")).toEqual([[true]])

    // Trigger a newer refresh before the first finishes
    await wrapper.setProps({ refreshToken: 1 })
    await flushPromises()

    expect(wrapper.text()).toContain("99 个回合")
    expect(wrapper.emitted("loading-change")).toEqual([[true], [false]])

    // First (stale) response resolves late -> must be discarded
    resolveFirstMetrics(makeMetrics(7))
    resolveFirstRecon(makeReconciliation(336, 12))
    await flushPromises()

    expect(wrapper.text()).toContain("99 个回合")
    expect(wrapper.text()).not.toContain("12 个回合")
  })
})
