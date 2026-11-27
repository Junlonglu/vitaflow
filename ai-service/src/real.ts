/**
 * Real provider wiring (ticket 07).
 *
 * Unlike the faux mode, no model output is canned here: models and credentials
 * come from `<agentDir>/models.json` (openai-completions providers, apiKey with
 * $ENV expansion), so the operator configures providers without code changes.
 * Per-request model selection uses the pi model ref the FastAPI proxy sends
 * (AiModelConfig.pi_model_ref, e.g. "deepseek/deepseek-v4-flash-vision-exp").
 *
 * ModelRuntime.create() is offline by default (allowModelNetwork: false), so
 * startup never touches the network; models.json missing or empty only means
 * every per-request lookup fails with a clear error.
 */
import { createHash } from "node:crypto";
import { join } from "node:path";
import { ModelRuntime } from "@earendil-works/pi-coding-agent";
import type { Model } from "@earendil-works/pi-ai/compat";
import { assertPublicTarget } from "./ssrf.js";

export interface RealRuntime {
  kind: "real";
  modelRuntime: ModelRuntime;
  /** Per-runtime BYOK LRU + active-turn refcount so rebuildRuntime resets cleanly and in-flight turns cannot be evicted. */
  byokRegistry?: Map<string, string>;
  byokActive?: Map<string, number>;
}

export interface ResolvedRealModel {
  model?: Model<string>;
  /** Set when the requested pi model ref is missing — surfaced to the caller as a chat error. */
  error?: string;
}

export function resolveRealModel(runtime: RealRuntime, modelRef: string | undefined): ResolvedRealModel {
  if (modelRef) {
    const slash = modelRef.indexOf("/");
    const provider = slash > 0 ? modelRef.slice(0, slash) : "";
    const id = slash > 0 ? modelRef.slice(slash + 1) : "";
    if (!provider || !id) {
      return { error: `模型引用格式应为 provider/model，收到：${modelRef}` };
    }
    const model = runtime.modelRuntime.getModel(provider, id);
    if (!model) {
      return { error: `模型 ${modelRef} 未在 models.json 中配置` };
    }
    return { model };
  }
  // No ref (config not mapped yet): fall back to the first model with
  // configured auth so the turn still runs under the operator's default.
  const available = runtime.modelRuntime.getAvailableSnapshot();
  if (!available.length) {
    return { error: "models.json 中没有已配置认证的模型，无法开始对话" };
  }
  return { model: available[0] };
}

export async function createRealRuntime(agentDir: string): Promise<RealRuntime> {
  const modelRuntime = await ModelRuntime.create({ modelsPath: join(agentDir, "models.json") });
  return { kind: "real", modelRuntime, byokRegistry: new Map(), byokActive: new Map() };
}

/**
 * Per-user "bring your own key" override (BYOK).
 *
 * The proxy resolves the encrypted credential and sends it per turn. Rather
 * than writing it into models.json (shared, operator-owned), register an
 * ephemeral extension provider on the in-memory ModelRuntime. The provider id
 * includes a hash of the whole config, so changing the key/URL/model registers
 * a new id instead of racing an in-flight turn that still uses the old one.
 */
export interface ByokOverride {
  /** Opaque owner tag from the proxy, e.g. "byok-42". */
  provider?: string;
  model: string;
  base_url: string;
  api_key: string;
  name?: string;
  context_window?: number;
  max_tokens?: number;
  supports_image?: boolean;
  /** Per-model reasoning strength; "auto"/"off" send no reasoning_effort. */
  reasoning_effort?: ReasoningEffort;
}

/** Mirrors backend REASONING_EFFORTS and catalog MODEL_EFFORTS; junk falls back to "auto". */
export type ReasoningEffort = "auto" | "off" | "minimal" | "low" | "medium" | "high" | "xhigh" | "max";
/** Anything but "auto" is a level we hand to createAgentSession ("off" included). */
export type ThinkingLevelSetting = Exclude<ReasoningEffort, "auto">;
const REASONING_LEVELS: readonly ReasoningEffort[] = ["minimal", "low", "medium", "high", "xhigh", "max"];

export function normalizeReasoningEffort(value: unknown): ReasoningEffort {
  return typeof value === "string" && (["auto", "off", ...REASONING_LEVELS] as string[]).includes(value)
    ? (value as ReasoningEffort)
    : "auto";
}

export interface ByokResolution {
  modelRef?: string;
  /** Only set when the provider needs an explicit thinking level this turn. */
  thinkingLevel?: ThinkingLevelSetting;
  error?: string;
}

/** Validate untrusted JSON from the proxy before it reaches ModelRuntime. */
export function parseByokOverride(value: unknown): ByokOverride | undefined {
  if (!value || typeof value !== "object" || Array.isArray(value)) return undefined;
  const raw = value as Record<string, unknown>;
  if (
    typeof raw.model !== "string" ||
    typeof raw.base_url !== "string" ||
    typeof raw.api_key !== "string" ||
    !raw.model.trim() ||
    !raw.base_url.trim() ||
    !raw.api_key.trim()
  ) {
    return undefined;
  }
  return {
    provider: typeof raw.provider === "string" ? raw.provider : undefined,
    model: raw.model,
    base_url: raw.base_url,
    api_key: raw.api_key,
    name: typeof raw.name === "string" ? raw.name : undefined,
    context_window: typeof raw.context_window === "number" ? raw.context_window : undefined,
    max_tokens: typeof raw.max_tokens === "number" ? raw.max_tokens : undefined,
    supports_image: raw.supports_image === true,
    reasoning_effort: normalizeReasoningEffort(raw.reasoning_effort),
  };
}

const MAX_CACHED_BYOK_PROVIDERS = 200;

function byokMaps(runtime: RealRuntime): { registry: Map<string, string>; active: Map<string, number> } {
  if (!runtime.byokRegistry) runtime.byokRegistry = new Map();
  if (!runtime.byokActive) runtime.byokActive = new Map();
  return { registry: runtime.byokRegistry, active: runtime.byokActive };
}

/** Acquire/release a BYOK provider lease around an in-flight turn so eviction skips active providers. */
export function acquireByokLease(runtime: RealRuntime, modelRef: string | undefined): () => void {
  if (!modelRef) return () => {};
  const providerId = modelRef.slice(0, modelRef.indexOf("/"));
  const { registry, active } = byokMaps(runtime);
  if (!providerId || !registry.has(providerId)) return () => {};
  active.set(providerId, (active.get(providerId) ?? 0) + 1);
  let released = false;
  return () => {
    if (released) return;
    released = true;
    const next = (active.get(providerId) ?? 1) - 1;
    if (next <= 0) active.delete(providerId);
    else active.set(providerId, next);
  };
}

function clampInt(value: unknown, fallback: number, min: number, max: number): number {
  const num = Number(value);
  return Number.isFinite(num) ? Math.min(max, Math.max(min, Math.trunc(num))) : fallback;
}

/**
 * Escape a user-supplied BYOK API key so `pi-coding-agent`'s config value
 * resolver treats it strictly as a literal string: never `!command` shell
 * execution and never `$ENV` / `${ENV}` interpolation.
 */
export function escapeConfigLiteral(raw: string): string {
  const escapedDollar = raw.replace(/\$/g, () => "$$");
  return escapedDollar.startsWith("!") ? `$${escapedDollar}` : escapedDollar;
}

export async function registerByokModel(
  runtime: RealRuntime,
  override: ByokOverride | undefined,
): Promise<ByokResolution> {
  if (!override || typeof override !== "object") return {};
  const model = String(override.model ?? "").trim();
  const baseUrl = String(override.base_url ?? "").trim().replace(/\/+$/, "");
  const apiKey = String(override.api_key ?? "").trim();
  if (!model || !baseUrl || !apiKey) {
    return { error: "自定义模型配置不完整（缺少模型名、接入地址或 API Key）" };
  }
  if (!/^https?:\/\//i.test(baseUrl)) {
    return { error: "自定义模型接入地址必须以 http(s):// 开头" };
  }
  // 每轮都解析一次（RF-012）：保存时的字面量校验拦不住「域名解析到内网」。
  // 顺带把主机登记进 outbound guard，连接时的解析与重定向策略都由它兜住。
  const target = await assertPublicTarget(baseUrl);
  if (!target.ok) {
    return { error: target.error ?? "自定义模型接入地址不可用" };
  }

  const owner = String(override.provider ?? "byok-user").replace(/[^a-zA-Z0-9_-]/g, "").slice(0, 40) || "byok-user";
  const effort = normalizeReasoningEffort(override.reasoning_effort);
  const reasoning = REASONING_LEVELS.includes(effort);
  const contextWindow = clampInt(override.context_window, 32_000, 1_024, 2_000_000);
  const maxTokens = clampInt(override.max_tokens, 4_096, 256, 65_536);
  const supportsImage = override.supports_image === true;
  // Capability params & effort all change the registered model shape, so they
  // belong in the signature: editing supports_image/window/effort registers a
  // fresh providerId instead of serving a stale cached shape or racing turns.
  const signature = `${baseUrl}|${model}|${apiKey}|${effort}|${supportsImage ? 1 : 0}|${contextWindow}|${maxTokens}`;
  const digest = createHash("sha256").update(signature).digest("hex").slice(0, 10);
  const providerId = `${owner}-${digest}`;
  const { registry, active } = byokMaps(runtime);

  if (runtime.modelRuntime.getProvider(providerId)) {
    // Refresh LRU order on cache hit.
    registry.delete(providerId);
    registry.set(providerId, signature);
  } else {
    // Evict the least-recently-used idle registration (never evict an in-flight turn).
    if (registry.size >= MAX_CACHED_BYOK_PROVIDERS) {
      for (const candidate of registry.keys()) {
        if ((active.get(candidate) ?? 0) > 0) continue;
        runtime.modelRuntime.unregisterProvider(candidate);
        registry.delete(candidate);
        break;
      }
    }
    try {
      runtime.modelRuntime.registerProvider(providerId, {
        name: String(override.name ?? "用户自定义模型").slice(0, 60),
        baseUrl,
        apiKey: escapeConfigLiteral(apiKey),
        api: "openai-completions",
        models: [
          {
            id: model,
            name: model,
            reasoning,
            input: supportsImage ? ["text", "image"] : ["text"],
            cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
            contextWindow,
            maxTokens,
            // Explicitly opt in: pi-ai would otherwise auto-detect support from
            // the base URL and silently drop reasoning_effort for custom hosts.
            ...(reasoning
              ? { compat: { supportsReasoningEffort: true, thinkingFormat: "openai" as const } }
              : {}),
          },
        ],
      });
      registry.set(providerId, signature);
    } catch (err) {
      return { error: `自定义模型注册失败：${(err as Error).message}` };
    }
  }

  return {
    modelRef: `${providerId}/${model}`,
    ...(reasoning ? { thinkingLevel: effort as ThinkingLevelSetting } : {}),
  };
}
