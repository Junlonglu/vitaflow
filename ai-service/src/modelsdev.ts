// models.dev 元数据补全：只填空白，绝不覆盖手填值；不模糊匹配（错误的上下文窗口会破坏 pi 自动压缩）。
import type { CatalogFile } from "./catalog.js";

export const MODELS_DEV_API_URL = "https://models.dev/api.json";

const HOST_TO_DEV_KEY: [string, string][] = [
  ["deepseek.com", "deepseek"],
  ["bigmodel.cn", "zhipuai"],
  ["moonshot.cn", "moonshotai"],
  ["siliconflow", "siliconflow"],
  ["openrouter.ai", "openrouter"],
  ["volces.com", "volcengine"],
  ["aliyuncs.com", "alibaba"],
  ["minimax", "minimax"],
  ["x.ai", "xai"],
  ["openai.com", "openai"],
  ["anthropic.com", "anthropic"],
  ["googleapis.com", "google"],
];

export function guessModelsDevKey(baseUrl: string): string | null {
  const url = (baseUrl || "").trim().toLowerCase();
  if (!url) return null;
  for (const [needle, key] of HOST_TO_DEV_KEY) {
    if (url.includes(needle)) return key;
  }
  const host = url.replace(/^https?:\/\//, "").split("/")[0];
  const parts = host.split(".").filter((part) => !["api", "www", "v1", "open"].includes(part));
  return parts[0] && parts[0] !== host ? parts[0] : null;
}

export interface ModelsDevModel {
  id?: string;
  name?: string;
  reasoning?: boolean;
  attachment?: boolean;
  tool_call?: boolean;
  modalities?: { input?: string[]; output?: string[] };
  limit?: { context?: number; output?: number };
  cost?: { input?: number; output?: number; cache_read?: number; cache_write?: number };
  last_updated?: string;
}

export interface ModelsDevProvider {
  id?: string;
  name?: string;
  models?: Record<string, ModelsDevModel>;
}

export type ModelsDevData = Record<string, ModelsDevProvider>;

export interface ModelsDevModelMeta {
  provider: string;
  updated_at: string | null;
  synced_at: string;
}

const DEFAULT_TTL_MS = 6 * 60 * 60 * 1000;
let cache: { data: ModelsDevData; at: number } | null = null;

export function resetModelsDevCache(): void {
  cache = null;
}

export async function fetchModelsDev(
  fetchImpl: typeof fetch = globalThis.fetch,
  url: string = process.env.MODELS_DEV_API_URL || MODELS_DEV_API_URL,
): Promise<ModelsDevData> {
  if (cache && Date.now() - cache.at < DEFAULT_TTL_MS) return cache.data;
  let res: Response;
  try {
    res = await fetchImpl(url, { signal: AbortSignal.timeout(15_000) });
  } catch (err) {
    throw new Error(`无法访问模型资料库 models.dev：${(err as Error).message}`, { cause: err });
  }
  if (!res.ok) {
    throw new Error(`模型资料库 models.dev 响应异常（HTTP ${res.status}）`);
  }
  const parsed: unknown = await res.json();
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("models.dev 返回的数据不是预期的对象结构");
  }
  cache = { data: parsed as ModelsDevData, at: Date.now() };
  return cache.data;
}

export interface ModelsDevSyncSummary {
  dev_provider: string | null;
  matched: number;
  filled: number;
}

function normalizeKey(value: string): string {
  return value.trim().toLowerCase();
}

function devInputModalities(model: ModelsDevModel): string[] | undefined {
  const raw = model.modalities?.input;
  if (!Array.isArray(raw) || !raw.length) return undefined;
  const input = raw.includes("image") ? ["text", "image"] : ["text"];
  return input;
}

function devCost(model: ModelsDevModel): { input: number; output: number; cacheRead: number; cacheWrite: number } | undefined {
  const cost = model.cost;
  if (!cost || typeof cost !== "object") return undefined;
  if (typeof cost.input !== "number" || typeof cost.output !== "number") return undefined;
  return {
    input: cost.input,
    output: cost.output,
    cacheRead: typeof cost.cache_read === "number" ? cost.cache_read : 0,
    cacheWrite: typeof cost.cache_write === "number" ? cost.cache_write : 0,
  };
}

export function enrichProviderFromModelsDev(
  providerKey: string,
  provider: CatalogFile["providers"][string],
  dev: ModelsDevData,
  now: Date,
): ModelsDevSyncSummary {
  const models = provider.models || [];
  const summary: ModelsDevSyncSummary = { dev_provider: null, matched: 0, filled: 0 };

  const direct = dev[providerKey] ?? dev[normalizeKey(providerKey)];
  if (direct) summary.dev_provider = String(direct.id ?? normalizeKey(providerKey));

  // 多服务商共享同名 model_id 时记为 null 放弃匹配，避免挂错上下文窗口或价格。
  const globalById = new Map<string, { devProvider: string; model: ModelsDevModel } | null>();
  if (!direct && models.length) {
    for (const [devKey, devProvider] of Object.entries(dev)) {
      for (const [modelId, model] of Object.entries(devProvider.models || {})) {
        if (!globalById.has(modelId)) {
          globalById.set(modelId, { devProvider: devKey, model });
        } else {
          globalById.set(modelId, null);
        }
      }
    }
  }

  for (const model of models) {
    const fallback = direct ? null : (globalById.get(model.id) ?? null);
    const entry = direct ? (direct.models || {})[model.id] : fallback?.model;
    const devProviderId = direct ? summary.dev_provider : (fallback?.devProvider ?? null);
    if (!entry || !devProviderId) continue;

    summary.matched += 1;
    const meta = { ...model.meta } as { models_dev?: ModelsDevModelMeta };

    if (model.contextWindow === undefined && typeof entry.limit?.context === "number") {
      model.contextWindow = entry.limit.context;
      summary.filled += 1;
    }
    if (model.maxTokens === undefined && typeof entry.limit?.output === "number") {
      model.maxTokens = entry.limit.output;
      summary.filled += 1;
    }
    if (model.reasoning === undefined && typeof entry.reasoning === "boolean") {
      model.reasoning = entry.reasoning;
      summary.filled += 1;
    }
    if (model.input === undefined) {
      const input = devInputModalities(entry);
      if (input) {
        model.input = input;
        summary.filled += 1;
      }
    }
    if (model.cost === undefined) {
      const cost = devCost(entry);
      if (cost) {
        model.cost = cost;
        summary.filled += 1;
      }
    }
    meta.models_dev = {
      provider: devProviderId,
      updated_at: typeof entry.last_updated === "string" ? entry.last_updated : null,
      synced_at: now.toISOString(),
    };
    model.meta = meta;
  }
  return summary;
}

export function enrichCatalogFromModelsDev(
  catalog: CatalogFile,
  dev: ModelsDevData,
  now: Date = new Date(),
): Record<string, ModelsDevSyncSummary> {
  const summaries: Record<string, ModelsDevSyncSummary> = {};
  for (const [key, provider] of Object.entries(catalog.providers || {})) {
    summaries[key] = enrichProviderFromModelsDev(key, provider, dev, now);
  }
  return summaries;
}
