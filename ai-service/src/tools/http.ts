import { TOOL_HTTP_TIMEOUT_MS } from "../config.js";

export function toolHttpSignal(signal?: AbortSignal): AbortSignal {
  const timeout = AbortSignal.timeout(TOOL_HTTP_TIMEOUT_MS);
  return signal ? AbortSignal.any([signal, timeout]) : timeout;
}

export function fetchFailureDetail(err: unknown): string {
  if (err instanceof Error && err.name === "TimeoutError") {
    return `校验请求超时（${TOOL_HTTP_TIMEOUT_MS}ms）`;
  }
  return err instanceof Error ? err.message : String(err);
}

export function categoryGuidance(category: unknown): string {
  if (category === "business") return "请调整方案（只使用用户或简历中已出现的数据），不要原样重试。";
  if (category === "infra") return "校验服务暂时不可用，请告知用户稍后再试。";
  return "请修正参数后重新调用。";
}

export function envelopeCategory(data: unknown): string {
  const category = (data as { category?: unknown } | null)?.category;
  return typeof category === "string" && category ? category : "validation";
}
