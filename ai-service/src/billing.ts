// 全链路唯一的重试点（避免多层重试相乘放大流量）；全部失败时输出 RECONCILE 结构化日志供人工补账。
import type { TurnTiming } from "./agent.js";
import type { ToolQualityStep } from "./tools/labels.js";
import type { ModelUsage } from "./usage.js";

export interface UsageReportDeps {
  fetch: typeof globalThis.fetch;
  fastapiBaseUrl: string;
  serviceToken: string;
  /** 回合票据：绑定用户与回合身份，缺失即 401。 */
  turnTicket: string;
}

export interface UsageReportPayload {
  user_id: number;
  resume_id: number;
  /** 被回复的用户消息 id，后端作为计费幂等键避免重试重复扣点。 */
  turn_id?: number;
  usage: ModelUsage[];
  feature?: string;
  tool_calls?: number;
  tool_quality?: ToolQualityStep[];
  turn_timing?: TurnTiming;
  status?: "failed";
  error_message?: string;
  /** 路由解析前的原始引用（如 group/x），供后端按组策略结算。 */
  requested_ref?: string;
}

const MAX_ATTEMPTS = 3;
const BASE_BACKOFF_MS = 300;

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

const MAX_RETRY_AFTER_MS = 10_000;

function backoffMs(attempt: number, retryAfterHeader: string | null): number {
  const retryAfterSeconds = retryAfterHeader ? Number(retryAfterHeader) : NaN;
  if (Number.isFinite(retryAfterSeconds) && retryAfterSeconds >= 0) {
    return Math.min(retryAfterSeconds * 1000, MAX_RETRY_AFTER_MS);
  }
  return BASE_BACKOFF_MS * 2 ** attempt + Math.floor(Math.random() * 150);
}

function retryableStatus(status: number): boolean {
  return status === 429 || status >= 500;
}

function usageSummary(usage: ModelUsage[]): string {
  return usage
    .map((entry) => `${entry.provider}/${entry.model}:in=${entry.input_tokens},out=${entry.output_tokens},total=${entry.total_tokens}`)
    .join(";");
}

export async function reportUsage(deps: UsageReportDeps, payload: UsageReportPayload): Promise<boolean> {
  const url = `${deps.fastapiBaseUrl.replace(/\/+$/, "")}/api/ai/service/usage`;
  for (let attempt = 0; attempt < MAX_ATTEMPTS; attempt++) {
    let resp: Response;
    try {
      resp = await deps.fetch(url, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "x-ai-service-token": deps.serviceToken,
          "x-turn-ticket": deps.turnTicket,
        },
        body: JSON.stringify(payload),
        // 对话流已发完，限定超时避免挂起占住请求收尾。
        signal: AbortSignal.timeout(10_000),
      });
    } catch (err) {
      if (attempt === MAX_ATTEMPTS - 1) {
        console.error(
          `[vitaflow-ai] RECONCILE usage report unreachable after ${MAX_ATTEMPTS} attempts:`,
          JSON.stringify({ user_id: payload.user_id, resume_id: payload.resume_id, turn_id: payload.turn_id, feature: payload.feature, usage: usageSummary(payload.usage), error: String(err) }),
        );
        return false;
      }
      await delay(backoffMs(attempt, null));
      continue;
    }
    if (resp.ok) return true;
    // 4xx 属鉴权或结构错误，重试无意义，直接放弃。
    if (!retryableStatus(resp.status)) {
      console.error(`[vitaflow-ai] usage report rejected by FastAPI (status ${resp.status})`);
      return false;
    }
    if (attempt === MAX_ATTEMPTS - 1) {
      console.error(
        `[vitaflow-ai] RECONCILE usage report failed after ${MAX_ATTEMPTS} attempts (last status ${resp.status}):`,
        JSON.stringify({ user_id: payload.user_id, resume_id: payload.resume_id, turn_id: payload.turn_id, feature: payload.feature, usage: usageSummary(payload.usage) }),
      );
      return false;
    }
    await delay(backoffMs(attempt, resp.headers.get("retry-after")));
  }
  return false;
}
