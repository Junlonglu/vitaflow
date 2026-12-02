export interface ServiceConfig {
  port: number;
  serviceToken: string;
  provider: "faux" | "real";
  turnTimeoutMs: number;
  bodyLimitBytes: number;
  fastapiBaseUrl: string;
  searchProvider: "none" | "bocha" | "tavily";
  searchApiKey: string;
  searchBaseUrl?: string;
  searchMaxResults: number;
}

function positiveInt(raw: unknown, fallback: number, min = 1, max = Number.MAX_SAFE_INTEGER): number {
  const n = Number(raw);
  if (!Number.isFinite(n) || n < min) return fallback;
  return Math.min(Math.trunc(n), max);
}

export function loadConfig(): ServiceConfig {
  const provider = (process.env.PI_PROVIDER || "faux").toLowerCase();
  const searchProviderRaw = (process.env.SEARCH_PROVIDER || "none").toLowerCase();
  return {
    port: positiveInt(process.env.PORT || 8300, 8300, 1, 65535),
    serviceToken: (process.env.AI_SERVICE_TOKEN || "").trim(),
    provider: provider === "real" ? "real" : "faux",
    // 与后端 core/contracts.py::AI_TURN_TIMEOUT_MS 保持一致，避免本地与容器超时口径不一致。
    turnTimeoutMs: positiveInt(process.env.AI_TURN_TIMEOUT_MS || 300_000, 300_000, 1_000),
    // 与后端 core/contracts.py::NODE_BODY_MAX_BYTES 对应，启动自检通过 /v1/contracts 核对。
    bodyLimitBytes: positiveInt(process.env.AI_BODY_LIMIT_MB || 32, 32, 1, 256) * 1024 * 1024,
    fastapiBaseUrl: (process.env.PI_FASTAPI_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, ""),
    searchProvider: searchProviderRaw === "bocha" || searchProviderRaw === "tavily" ? searchProviderRaw : "none",
    searchApiKey: process.env.SEARCH_API_KEY || "",
    searchBaseUrl: process.env.SEARCH_BASE_URL || undefined,
    searchMaxResults: positiveInt(process.env.SEARCH_MAX_RESULTS || 5, 5, 1, 10),
  };
}

export function isSearchEnabled(config: Pick<ServiceConfig, "searchProvider" | "searchApiKey">): boolean {
  return config.searchProvider !== "none" && Boolean(config.searchApiKey);
}

// 限制单次工具回调耗时，避免后端挂起拖住整个对话回合直到回合超时。
export const TOOL_HTTP_TIMEOUT_MS = positiveInt(process.env.AI_TOOL_HTTP_TIMEOUT_MS || 15_000, 15_000, 1_000);
