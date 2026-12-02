import { beforeEach, describe, expect, it, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import type { AdminMetrics, AdminReconciliation } from "@/api/admin"
import AdminObservabilityPanel from "../AdminObservabilityPanel.vue"

const adminApi = vi.hoisted(() => ({
  getAdminMetricsApi: vi.fn(),
  getAdminReconciliationApi: vi.fn(),
  runAdminSweepApi: vi.fn(),
}))

vi.mock("@/api/admin", () => adminApi)
vi.mock("@/utils/toast", () => ({ showGlobalToast: vi.fn() }))

function makePending(total = 0): AdminMetrics["tasks"]["pending"] {
  return {
    total,
    buckets: { lt_1m: total, lt_5m: 0, lt_15m: 0, gte_15m: 0 },
    overdue: 0,
    no_lease: 0,
    long_running: 0,
    longest_seconds: 0,
  }
}

function makeMetrics(active = 0): AdminMetrics {
  return {
    runtime: {
      db_pool: {
        status: "ok",
        size: 10,
        checkedout: 1,
        checkedin: 9,
        wait: { label: "db_pool_wait", samples: 10, count: 10, avg_ms: 0.1, p95_ms: 0.2, max_ms: 0.5 },
      },
      threads: { available: true, borrowed: 1, total: 40, idle: 39 },
      pdf: {
        active,
        waiting: 0,
        wait: { label: "pdf_wait", samples: 0, count: 0, avg_ms: 0, p95_ms: 0, max_ms: 0 },
      },
      counters: {},
    },
    tasks: {
      pending: makePending(0),
      turns: { turns: 10, delivered: 10, failed: 0, success_rate: 100 },
      window_hours: 24,
    },
    maintenance: {},
  }
}

function makeReconciliation(hours: number, total: number): AdminReconciliation {
  return {
    healthy: true,
    window: { hours, since: "2026-12-01T00:00:00Z", until: "2026-12-02T00:00:00Z", limit: 200 },
    unhealthy: {},
    turns: { summary: { total }, rows: [] },
    balance: { mismatched: 0, users: [] },
    missing_billing: { total: 0, items: [] },
    delivered_unbilled: { total: 0, items: [] },
    ghost_tasks: { total: 0, items: [] },
    pending_tasks: makePending(0),
  }
}

describe("AdminObservabilityPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it("emits loading-change while fetching and ignores stale out-of-order responses", async () => {
    let resolveFirstMetrics!: (v: AdminMetrics) => void
    let resolveFirstRecon!: (v: AdminReconciliation) => void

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
