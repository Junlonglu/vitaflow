// L1 隐私边界：只记录结构与计数，不记录任何简历内容、用户原话或工具入参原文。
import { createHash, randomUUID } from "node:crypto";
import type { ModelUsage } from "./usage.js";

export const TRACE_SCHEMA_VERSION = 1;

export type TraceEventType = "turn_start" | "tool_call" | "tool_result" | "turn_end";

export interface TraceEvent {
  v: number;
  seq: number;
  type: TraceEventType;
  trace_id: string;
  ts: number;
  t_ms: number;
  [key: string]: unknown;
}

export interface TraceVersions {
  rules: string;
  schema: string;
  skill: string | null;
  prompt_chars: number;
  agent: string;
}

export interface TraceContextShape {
  resume_chars: number;
  history_turns: number;
  summary_chars: number;
  skills_declared: number;
}

export interface TraceMeta {
  user_id: number;
  resume_id: number;
  turn_id: number | null;
  session_id: number | null;
  trigger: "skill_command" | "free_text" | "regenerate" | "question_answer";
  skill: { id: string; name: string } | null;
  versions: TraceVersions;
  model: { provider: string; model: string; thinking: string };
  context: TraceContextShape;
  input: { chars: number; attachments: number };
}

export interface ArgsDigest {
  keys: string[];
  args_chars: number;
  sections?: string[];
  items?: number;
  fields?: number;
  removed?: number;
  from_library?: number;
  query_chars?: number;
  kind?: string;
  count?: number;
  questions?: number;
  skill?: string;
}

export interface TurnTracePayload {
  trace_id: string;
  turn_id: number | null;
  session_id: number | null;
  user_id: number;
  resume_id: number;
  outcome: "ok" | "failed";
  model: string;
  prompt_versions: TraceVersions;
  events: TraceEvent[];
}

export interface ToolCallInput {
  callId: string;
  name: string;
  args: unknown;
}

export interface ToolResultInput {
  callId: string;
  name: string;
  ok: boolean;
  category?: string;
  durationMs?: number;
  reasonChars?: number;
}

export interface TurnEndInput {
  outcome: "ok" | "failed";
  error?: string;
  timing?: Record<string, number | null>;
  usage?: ModelUsage[];
  replyChars: number;
  steps: { tool_calls: number; skills: number; thinking_chars: number };
}

export interface TurnTracer {
  readonly traceId: string;
  toolCall(input: ToolCallInput): void;
  toolResult(input: ToolResultInput): void;
  setModel(provider: string, model: string): void;
  end(input: TurnEndInput): void;
  snapshot(): TurnTracePayload | null;
}

export function versionTag(prefix: "r" | "s", text: string): string {
  return `${prefix}${createHash("sha256").update(text, "utf8").digest("hex").slice(0, 10)}`;
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
}

export function argsDigest(toolName: string, args: unknown): ArgsDigest {
  const record = asRecord(args);
  const digest: ArgsDigest = {
    keys: Object.keys(record).sort(),
    args_chars: JSON.stringify(args ?? {}).length,
  };

  if (toolName === "update_resume") {
    const changes = Array.isArray(record.changes) ? record.changes : [];
    const sections = new Set<string>();
    let items = 0;
    let fields = 0;
    let removed = 0;
    for (const change of changes) {
      const entry = asRecord(change);
      const section = String(entry.section ?? "").trim();
      if (section) sections.add(section);
      if (Array.isArray(entry.items)) items += entry.items.length;
      const fieldBag = asRecord(entry.fields);
      fields += Object.keys(fieldBag).length;
      if (Array.isArray(entry.removed_ids)) removed += entry.removed_ids.length;
    }
    digest.sections = [...sections];
    digest.items = items;
    digest.fields = fields;
    if (removed) digest.removed = removed;
    digest.from_library = Array.isArray(record.from_library) ? record.from_library.length : 0;
    return digest;
  }

  if (toolName === "save_library") {
    const items = Array.isArray(record.items) ? record.items : [];
    digest.items = items.length;
    // 带 id 表示更新已有条目，用于区分新增与更新。
    digest.from_library = items.filter((item) => {
      const id = asRecord(item).id;
      return id !== undefined && id !== null && id !== "";
    }).length;
    return digest;
  }

  if (toolName === "search_library" || toolName === "web_search") {
    digest.query_chars = String(record.query ?? "").trim().length;
    if (toolName === "search_library" && record.kind) digest.kind = String(record.kind).slice(0, 20);
    const count = Number(record.limit ?? record.count);
    if (Number.isFinite(count)) digest.count = count;
    return digest;
  }

  if (toolName === "ask_user") {
    digest.questions = Array.isArray(record.questions) ? record.questions.length : 0;
    return digest;
  }

  if (toolName === "use_skill") {
    digest.skill = String(record.name ?? "").slice(0, 30) || undefined;
    return digest;
  }

  return digest;
}

function sumUsage(usage: ModelUsage[]): { input: number; output: number; cache_read: number } {
  return usage.reduce(
    (acc, entry) => ({
      input: acc.input + (entry.input_tokens || 0),
      output: acc.output + (entry.output_tokens || 0),
      cache_read: acc.cache_read + (entry.cache_read_tokens || 0),
    }),
    { input: 0, output: 0, cache_read: 0 },
  );
}

export function createTurnTrace(meta: TraceMeta, startedAt = Date.now()): TurnTracer {
  const traceId = randomUUID();
  const events: TraceEvent[] = [];
  let finished: TurnTracePayload | null = null;
  let activeProvider = meta.model.provider;
  let activeModel = meta.model.model;

  const push = (type: TraceEventType, fields: Record<string, unknown>): void => {
    const now = Date.now();
    events.push({
      v: TRACE_SCHEMA_VERSION,
      seq: events.length,
      type,
      trace_id: traceId,
      ts: now,
      t_ms: now - startedAt,
      ...fields,
    });
  };

  push("turn_start", {
    turn_id: meta.turn_id,
    session_id: meta.session_id,
    resume_id: meta.resume_id,
    user_ref: `u:${meta.user_id}`,
    trigger: meta.trigger,
    skill: meta.skill,
    versions: meta.versions,
    model: meta.model,
    context: meta.context,
    input: meta.input,
  });

  return {
    traceId,
    toolCall({ callId, name, args }) {
      push("tool_call", { call_id: callId, name, args_digest: argsDigest(name, args), args_ref: null });
    },
    toolResult({ callId, name, ok, category, durationMs, reasonChars }) {
      push("tool_result", {
        call_id: callId,
        name,
        ok,
        category: category ?? null,
        reason_chars: reasonChars ?? 0,
        ...(durationMs !== undefined ? { duration_ms: durationMs } : {}),
      });
    },
    setModel(provider, model) {
      activeProvider = provider;
      activeModel = model;
      const start = events[0];
      if (start?.type === "turn_start") {
        const current = (start.model ?? {}) as Record<string, unknown>;
        start.model = { ...current, provider, model };
      }
      // 同步更新已生成的终态快照。
      if (finished) finished.model = `${provider}/${model}`;
    },
    end({ outcome, error, timing, usage, replyChars, steps }) {
      push("turn_end", {
        outcome,
        ...(error ? { error: { message: error.slice(0, 400) } } : {}),
        timing: timing ?? null,
        usage: sumUsage(usage ?? []),
        reply_chars: replyChars,
        steps,
      });
      finished = {
        trace_id: traceId,
        turn_id: meta.turn_id,
        session_id: meta.session_id,
        user_id: meta.user_id,
        resume_id: meta.resume_id,
        outcome,
        model: `${activeProvider}/${activeModel}`,
        prompt_versions: meta.versions,
        events: events.map((event) => ({ ...event })),
      };
    },
    snapshot() {
      return finished;
    },
  };
}

export interface TraceReportDeps {
  fetch: typeof globalThis.fetch;
  fastapiBaseUrl: string;
  serviceToken: string;
  turnTicket: string;
}

const MAX_ATTEMPTS = 2;
const RETRY_DELAY_MS = 200;

// 轨迹属分析数据，仅做一次轻重试，避免放大后端压力。
export async function reportTrace(deps: TraceReportDeps, payload: TurnTracePayload): Promise<boolean> {
  const url = `${deps.fastapiBaseUrl.replace(/\/+$/, "")}/api/ai/service/trace`;
  for (let attempt = 0; attempt < MAX_ATTEMPTS; attempt++) {
    let resp: Response;
    try {
      resp = await deps.fetch(url, {
        method: "POST",
        headers: { "content-type": "application/json", "x-ai-service-token": deps.serviceToken, "x-turn-ticket": deps.turnTicket },
        body: JSON.stringify(payload),
        signal: AbortSignal.timeout(5_000),
      });
    } catch (err) {
      if (attempt === MAX_ATTEMPTS - 1) {
        console.error(
          `[vitaflow-ai] trace report dropped (${payload.trace_id}):`,
          err instanceof Error ? err.message : String(err),
        );
        return false;
      }
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
      continue;
    }
    if (resp.ok) return true;
    // 4xx 是形状/鉴权问题，重试只会得到同样的拒绝。
    if (resp.status !== 429 && resp.status < 500) {
      console.error(`[vitaflow-ai] trace report rejected (status ${resp.status}, trace ${payload.trace_id})`);
      return false;
    }
    if (attempt === MAX_ATTEMPTS - 1) {
      console.error(`[vitaflow-ai] trace report failed after ${MAX_ATTEMPTS} attempts (status ${resp.status})`);
      return false;
    }
    await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
  }
  return false;
}
