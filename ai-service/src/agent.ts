import { join } from "node:path";
import { createAgentSession, DefaultResourceLoader, SessionManager, SettingsManager } from "@earendil-works/pi-coding-agent";
import type { ImageContent, Model } from "@earendil-works/pi-ai/compat";
import { isSearchEnabled, type ServiceConfig } from "./config.js";
import type { FauxRuntime, FauxToolPlanStep } from "./faux.js";
import type { RealRuntime } from "./real.js";
import type { ModelUsage } from "./usage.js";
import { createUsageAggregator } from "./usage.js";
import { resolveRealModel } from "./real.js";
import type { TaskType } from "./taskPrompts.js";
import { createUpdateResumeTool } from "./tools/resume.js";
import { createLibraryTools } from "./tools/library.js";
import { createAskUserTool } from "./tools/questions.js";
import { createUseSkillTool } from "./tools/skill.js";
import { createTurnState, type TurnState } from "./tools/state.js";
import { createWebSearchTool } from "./tools/search.js";
import { skillTraceEntry, toolQualitySteps, toolStepEnd, toolStepLabel, type ToolQualityStep, type ToolTraceEntry } from "./tools/labels.js";
import type { TurnTracer } from "./trace.js";

export type ChatRuntime = FauxRuntime | RealRuntime;

export type ChatStreamEvent =
  | { type: "start"; data: Record<string, unknown> }
  | { type: "phase"; phase: string; text: string }
  | { type: "delta"; text: string }
  | { type: "thinking"; text: string }
  | { type: "tool"; data: ToolTraceEntry }
  // 一次性任务把 usage 附在 result 事件上，供后端同步结算（不走 reportUsage 回调）。
  | { type: "result"; data: Record<string, unknown>; usage?: ModelUsage[] }
  | { type: "error"; message: string };

export interface AgentInput {
  message: string;
  systemPrompt: string;
  config: ServiceConfig;
  runtime: ChatRuntime;
  modelRef?: string;
  userId: number;
  resumeId: number;
  /** 回合票据：绑定用户/简历/消息身份，空串代表无身份回合（回调会被后端 401）。 */
  turnTicket: string;
  /** 回调必填，避免多标签页并发时后端回落到「最近活跃会话」拿错守卫证据。 */
  sessionId?: number;
  toolPlan?: FauxToolPlanStep;
  images?: ImageContent[];
  /** 命令/卡片注入的技能，用于补一条同构的 kind="skill" 活动行。 */
  skill?: { id: string; name: string };
  thinkingLevel?: "off" | "minimal" | "low" | "medium" | "high" | "xhigh" | "max";
  trace?: TurnTracer;
}

type Emit = (event: ChatStreamEvent) => void;

export type TurnTiming = Record<string, number | null>;

export interface ChatTurnOutcome {
  /** 失败回合始终返回空数组（不计费），但仍上报 status="failed" 计入成功率。 */
  usage: ModelUsage[];
  failed: boolean;
  error?: string;
  toolCalls: number;
  toolQuality: ToolQualityStep[];
  timing?: TurnTiming;
}

export interface TaskAgentInput {
  task: TaskType;
  message: string;
  systemPrompt: string;
  config: ServiceConfig;
  runtime: ChatRuntime;
  modelRef?: string;
  images?: ImageContent[];
  fauxReplyOverride?: string | string[];
}

function parseModelJson(text: string): unknown {
  let cleaned = text.trim();
  const fence = cleaned.match(/```(?:json)?\s*([\s\S]*?)\s*```/i);
  if (fence) cleaned = fence[1].trim();
  const firstBrace = cleaned.indexOf("{");
  const lastBrace = cleaned.lastIndexOf("}");
  if (firstBrace > 0 || (lastBrace !== -1 && lastBrace < cleaned.length - 1)) {
    if (firstBrace !== -1 && lastBrace > firstBrace) {
      cleaned = cleaned.slice(firstBrace, lastBrace + 1);
    }
  }
  // 先原样解析，避免合法字符串内含 `,}` / `,]` 被尾逗号正则误伤。
  try {
    return JSON.parse(cleaned);
  } catch {
    cleaned = cleaned.replace(/,\s*([}\]])/g, "$1");
    return JSON.parse(cleaned);
  }
}

function toolStageText(toolName: string): string {
  if (toolName === "search_library") return "正在读取信息库";
  if (toolName === "save_library") return "正在整理信息";
  if (toolName === "web_search") return "正在联网核实";
  if (toolName === "use_skill") return "正在准备方法";
  return "正在改简历";
}

function payloadLength(value: unknown): number {
  try {
    return JSON.stringify(value ?? "").length;
  } catch {
    return 0;
  }
}

function buildAssistantMessage(text: string, now: number) {
  return {
    id: now,
    role: "assistant",
    content: text,
    attachments: [],
    suggestions: [],
    optimized_resume_data: null,
    action_status: "none",
    create_time: new Date(now).toISOString(),
  };
}

export async function runChat(input: AgentInput, emit: Emit, signal?: AbortSignal): Promise<ChatTurnOutcome> {
  const { message, systemPrompt, config, runtime, modelRef, userId, resumeId, sessionId, toolPlan, images } = input;
  const trace = input.trace;
  const traceSteps = { tool_calls: 0, skills: 0, thinking_chars: 0 };
  const cwd = process.cwd();
  // 隔离到项目目录，避免读取宿主全局 ~/.pi/agent 下的无关认证与技能。
  const agentDir = join(cwd, ".pi-agent");

  let model = runtime.kind === "faux" ? runtime.model : undefined;
  if (runtime.kind === "real") {
    const resolved = resolveRealModel(runtime, modelRef);
    if (!resolved.model) {
      emit({ type: "error", message: resolved.error ?? "模型不可用" });
      trace?.end({ outcome: "failed", error: resolved.error ?? "模型不可用", replyChars: 0, steps: traceSteps });
      return { usage: [], failed: true, error: resolved.error ?? "模型不可用", toolCalls: 0, toolQuality: [] };
    }
    model = resolved.model;
  }
  if (!model) {
    emit({ type: "error", message: "没有可用的模型" });
    trace?.end({ outcome: "failed", error: "没有可用的模型", replyChars: 0, steps: traceSteps });
    return { usage: [], failed: true, error: "没有可用的模型", toolCalls: 0, toolQuality: [] };
  }
  // 平台未配 model_ref 时 server 只能猜测，这里用实际解析出的模型补准轨迹。
  trace?.setModel(model.provider, model.id);

  const toolState: TurnState = createTurnState();
  const toolTrace: ToolTraceEntry[] = [];
  const toolStarts = new Map<string, number>();
  const turnStart = Date.now();
  let firstTokenAt: number | undefined;
  let toolTotalMs = 0;
  const toolDeps = {
    fetch: globalThis.fetch,
    fastapiBaseUrl: config.fastapiBaseUrl,
    serviceToken: config.serviceToken,
    turnTicket: input.turnTicket,
    userId,
    resumeId,
    sessionId,
    state: toolState,
  };
  const resumeTool = createUpdateResumeTool(toolDeps);
  const libraryTools = createLibraryTools(toolDeps);
  const questionsTool = createAskUserTool(toolState);
  const skillTool = createUseSkillTool();
  const searchTool = isSearchEnabled(config)
    ? createWebSearchTool({
        fetch: globalThis.fetch,
        fastapiBaseUrl: config.fastapiBaseUrl,
        serviceToken: config.serviceToken,
        turnTicket: input.turnTicket,
        userId,
        resumeId,
        provider: config.searchProvider as "bocha" | "tavily",
        apiKey: config.searchApiKey,
        baseUrl: config.searchBaseUrl,
        maxResults: config.searchMaxResults,
      })
    : null;

  // 阶段单调前进不回退。
  const STAGE_ORDER = ["understanding", "working", "replying"] as const;
  type Stage = (typeof STAGE_ORDER)[number];
  let stageIndex = 0;
  let stageText = "";
  const advanceStage = (stage: Stage, text: string) => {
    const next = STAGE_ORDER.indexOf(stage);
    if (next < stageIndex) return;
    if (next === stageIndex && text === stageText) return;
    stageIndex = next;
    stageText = text;
    emit({ type: "phase", phase: stage, text });
  };

  const buildTurnTiming = (): TurnTiming => ({
    first_token_ms: firstTokenAt !== undefined ? firstTokenAt - turnStart : null,
    tool_ms: toolTotalMs,
    total_ms: Date.now() - turnStart,
    loader_ms: loaderDoneAt - resolveDoneAt,
    session_create_ms: sessionDoneAt - loaderDoneAt,
    provider_ttfb_ms: firstTokenAt !== undefined ? firstTokenAt - sessionDoneAt : null,
  });

  let resultSent = false;
  const sendResult = (text: string) => {
    if (resultSent) return;
    resultSent = true;
    const data: Record<string, unknown> = {
      assistant_message: buildAssistantMessage(text, Date.now()),
      timing: buildTurnTiming(),
    };
    if (toolState.pendingChange) {
      data.pending_change = toolState.pendingChange;
    }
    if (toolState.pendingFragments?.length) {
      data.pending_info_fragments = toolState.pendingFragments;
    }
    if (toolState.askedQuestions?.length) {
      data.pending_questions = toolState.askedQuestions;
    }
    if (toolTrace.length) {
      data.tool_trace = toolTrace;
    }
    emit({ type: "result", data });
  };

  const settingsManager = SettingsManager.inMemory();
  const loader = new DefaultResourceLoader({
    cwd,
    agentDir,
    settingsManager,
    // 覆盖 pi 默认编码助手人设并关闭文件系统发现，保持系统提示词可控。
    systemPromptOverride: () => systemPrompt,
    appendSystemPromptOverride: () => [],
    noContextFiles: true,
    noSkills: true,
    noExtensions: true,
    noPromptTemplates: true,
    noThemes: true,
  });
  const resolveDoneAt = Date.now();

  await loader.reload();
  const loaderDoneAt = Date.now();

  const { session, modelFallbackMessage } = await createAgentSession({
    cwd,
    agentDir,
    settingsManager,
    model,
    modelRuntime: runtime.modelRuntime,
    sessionManager: SessionManager.inMemory(cwd),
    resourceLoader: loader,
    // 禁用 pi 内置 read/bash/edit/write，所有写操作只能经 update_resume 走后端校验。
    tools: [
      "update_resume",
      "ask_user",
      "search_library",
      "save_library",
      "use_skill",
      ...(searchTool ? ["web_search" as const] : []),
    ],
    customTools: [resumeTool, ...libraryTools, questionsTool, skillTool, ...(searchTool ? [searchTool] : [])],
    // 非推理模型强制 off：强行开启思考档位可能导致返回空消息。
    thinkingLevel: input.thinkingLevel ?? (model.reasoning ? "medium" : "off"),
  });
  const sessionDoneAt = Date.now();

  if (modelFallbackMessage) {
    session.dispose();
    emit({ type: "error", message: `模型不可用：${modelFallbackMessage}` });
    const timing = buildTurnTiming();
    trace?.end({ outcome: "failed", error: `模型不可用：${modelFallbackMessage}`, timing, replyChars: 0, steps: traceSteps });
    return { usage: [], failed: true, error: `模型不可用：${modelFallbackMessage}`, toolCalls: 0, toolQuality: [], timing };
  }

  if (signal?.aborted) {
    session.dispose();
    const timing = buildTurnTiming();
    trace?.end({ outcome: "failed", error: "请求已取消", timing, replyChars: 0, steps: traceSteps });
    return { usage: [], failed: true, error: "请求已取消", toolCalls: 0, toolQuality: [], timing };
  }

  let text = "";
  let turnTimer: NodeJS.Timeout | undefined;
  let turnTimedOut = false;
  let sawError = false;
  let turnError: string | undefined;
  let lastStopReason: string | undefined;
  let lastErrorMessage: string | undefined;
  const usage = createUsageAggregator();
  const abortHandler = () => {
    void session.abort();
  };

  const unsubscribe = session.subscribe((event) => {
    if (event.type === "message_update") {
      const ae = event.assistantMessageEvent;
      if (ae?.type === "text_delta") {
        if (firstTokenAt === undefined) {
          firstTokenAt = Date.now();
          console.log(`[vitaflow-ai] first token +${firstTokenAt - turnStart}ms (loader ${loaderDoneAt - resolveDoneAt} / session ${sessionDoneAt - loaderDoneAt} / provider ttfb ${firstTokenAt - sessionDoneAt})`);
        }
        text += ae.delta;
        advanceStage("replying", "正在组织回复");
        emit({ type: "delta", text: ae.delta });
      }
      if (ae?.type === "thinking_delta") {
        if (firstTokenAt === undefined) {
          firstTokenAt = Date.now();
          console.log(`[vitaflow-ai] first token +${firstTokenAt - turnStart}ms (loader ${loaderDoneAt - resolveDoneAt} / session ${sessionDoneAt - loaderDoneAt} / provider ttfb ${firstTokenAt - sessionDoneAt})`);
        }
        advanceStage("working", "正在思考");
        traceSteps.thinking_chars += ae.delta.length;
        emit({ type: "thinking", text: ae.delta });
      }
    }
    if (event.type === "message_end" && event.message?.role === "assistant") {
      const am = event.message as typeof event.message & { errorMessage?: string };
      lastStopReason = am.stopReason;
      lastErrorMessage = am.errorMessage;
      if (am.usage) {
        usage.add(
          {
            provider: am.provider,
            model: am.model,
            input: am.usage.input,
            output: am.usage.output,
            cacheRead: am.usage.cacheRead,
            cacheWrite: am.usage.cacheWrite,
            totalTokens: am.usage.totalTokens,
          },
          { stopReason: am.stopReason },
        );
      }
    }
    if (event.type === "tool_execution_start") {
      // ask_user 结束回合等用户回答，不切到「处理中」阶段。
      if (event.toolName !== "ask_user") {
        advanceStage("working", toolStageText(event.toolName));
      }
      const entry: ToolTraceEntry = {
        id: event.toolCallId,
        name: event.toolName,
        ...(event.toolName === "use_skill" ? { kind: "skill" as const } : {}),
        label: toolStepLabel(event.toolName, event.args),
        status: "start",
      };
      toolTrace.push(entry);
      toolStarts.set(event.toolCallId, Date.now());
      // 发送副本：tool_execution_end 会原地改写 entry，避免篡改已发出的 start 事件。
      emit({ type: "tool", data: { ...entry } });
      trace?.toolCall({ callId: event.toolCallId, name: event.toolName, args: event.args });
    }
    if (event.type === "tool_execution_end") {
      const startedAt = toolStarts.get(event.toolCallId);
      toolStarts.delete(event.toolCallId);
      if (startedAt !== undefined) toolTotalMs += Date.now() - startedAt;
      const entry = toolTrace.find((item) => item.id === event.toolCallId && item.status === "start");
      const outcome = toolStepEnd(event.toolName, event.result, event.isError);
      const settled: ToolTraceEntry = {
        id: event.toolCallId,
        name: event.toolName,
        ...(entry?.kind ? { kind: entry.kind } : event.toolName === "use_skill" ? { kind: "skill" as const } : {}),
        label: entry?.label ?? toolStepLabel(event.toolName, undefined),
        status: "end",
        ok: outcome.ok,
        ...(outcome.detail ? { detail: outcome.detail } : {}),
        ...(outcome.category ? { category: outcome.category } : {}),
        ...(startedAt !== undefined ? { duration_ms: Date.now() - startedAt } : {}),
      };
      if (entry) {
        entry.status = "end";
        entry.ok = outcome.ok;
        entry.detail = settled.detail;
        entry.category = settled.category;
        entry.duration_ms = settled.duration_ms;
      }
      emit({ type: "tool", data: settled });
      trace?.toolResult({
        callId: event.toolCallId,
        name: event.toolName,
        ok: outcome.ok,
        category: outcome.category,
        durationMs: settled.duration_ms,
        reasonChars: event.isError ? payloadLength(event.result) : 0,
      });
    }
    if (event.type === "agent_settled") {
      if (turnTimedOut || lastStopReason === "error") {
        sawError = true;
        turnError = turnTimedOut
          ? "AI 响应超时，请稍后重试"
          : (lastErrorMessage || "模型调用失败，请稍后重试");
        if (!resultSent) {
          resultSent = true;
          emit({ type: "error", message: turnError });
        }
      } else if (signal?.aborted) {
        sawError = true;
        turnError = "请求已取消";
      } else {
        sendResult(text);
      }
    }
  });

  signal?.addEventListener("abort", abortHandler, { once: true });

  emit({ type: "start", data: {} });
  if (input.skill) {
    const entry = skillTraceEntry(input.skill);
    toolTrace.push(entry);
    emit({ type: "tool", data: { ...entry } });
  }
  emit({ type: "phase", phase: "understanding", text: "正在理解需求" });

  if (runtime.kind === "faux") {
    runtime.prepare(systemPrompt, message, toolPlan, images);
  }
  turnTimer = setTimeout(() => {
    turnTimedOut = true;
    void session.abort();
  }, config.turnTimeoutMs);

  try {
    const promptOptions = {
      expandPromptTemplates: false,
      ...(images?.length ? { images } : {}),
    };
    await session.prompt(message, promptOptions);
  } catch (err) {
    sawError = true;
    turnError = err instanceof Error ? err.message : String(err);
    if (!resultSent) {
      resultSent = true;
      emit({ type: "error", message: turnError || "AI 服务内部错误" });
    }
  } finally {
    if (turnTimer) clearTimeout(turnTimer);
    if (typeof signal?.removeEventListener === "function") {
      signal.removeEventListener("abort", abortHandler);
    }
    if (!sawError && (turnTimedOut || lastStopReason === "error")) {
      sawError = true;
      turnError = turnTimedOut
        ? "AI 响应超时，请稍后重试"
        : (lastErrorMessage || "模型调用失败，请稍后重试");
      if (!resultSent) {
        resultSent = true;
        emit({ type: "error", message: turnError });
      }
    }
    // 二次兜底：防止 prompt() 已结束但 agent_settled 未触发导致前端永久挂起。
    if (!sawError && !signal?.aborted) {
      sendResult(text);
    }
    unsubscribe();
    session.dispose();
  }
  // 技能加载行借道 tool_trace 展示，但不计入工具调用数与失败率。
  const toolCallCount = toolTrace.filter((entry) => (entry.kind ?? "tool") === "tool").length;
  traceSteps.tool_calls = toolCallCount;
  traceSteps.skills = toolTrace.filter((entry) => entry.kind === "skill").length;
  const timing = buildTurnTiming();
  if (sawError) {
    trace?.end({ outcome: "failed", error: turnError, timing, usage: [], replyChars: text.length, steps: traceSteps });
    return { usage: [], failed: true, error: turnError, toolCalls: toolCallCount, toolQuality: toolQualitySteps(toolTrace), timing };
  }
  const finalUsage = usage.snapshot();
  trace?.end({ outcome: "ok", timing, usage: finalUsage, replyChars: text.length, steps: traceSteps });
  return { usage: finalUsage, failed: false, toolCalls: toolCallCount, toolQuality: toolQualitySteps(toolTrace), timing };
}

export async function runTask(input: TaskAgentInput, emit: Emit, signal?: AbortSignal): Promise<ModelUsage[]> {
  const { task, message, systemPrompt, config, runtime, modelRef, images } = input;
  const cwd = process.cwd();
  const agentDir = join(cwd, ".pi-agent");

  let model = runtime.kind === "faux" ? runtime.model : undefined;
  if (runtime.kind === "real") {
    const resolved = resolveRealModel(runtime, modelRef);
    if (!resolved.model) {
      emit({ type: "error", message: resolved.error ?? "模型不可用" });
      return [];
    }
    model = resolved.model;
  }
  if (!model) {
    emit({ type: "error", message: "没有可用的模型" });
    return [];
  }

  const settingsManager = SettingsManager.inMemory();
  const loader = new DefaultResourceLoader({
    cwd,
    agentDir,
    settingsManager,
    systemPromptOverride: () => systemPrompt,
    appendSystemPromptOverride: () => [],
    noContextFiles: true,
    noSkills: true,
    noExtensions: true,
    noPromptTemplates: true,
    noThemes: true,
  });
  await loader.reload();

  const { session, modelFallbackMessage } = await createAgentSession({
    cwd,
    agentDir,
    settingsManager,
    model,
    modelRuntime: runtime.modelRuntime,
    sessionManager: SessionManager.inMemory(cwd),
    resourceLoader: loader,
    tools: [],
    thinkingLevel: "off",
  });

  if (modelFallbackMessage) {
    session.dispose();
    emit({ type: "error", message: `模型不可用：${modelFallbackMessage}` });
    return [];
  }
  if (signal?.aborted) {
    session.dispose();
    return [];
  }

  let text = "";
  let turnTimer: NodeJS.Timeout | undefined;
  let turnTimedOut = false;
  let reportedUsage: ModelUsage[] = [];
  let sawError = false;
  let lastStopReason: string | undefined;
  let lastErrorMessage: string | undefined;
  let resultSent = false;
  let parseFailed = false;
  let parseError = "";
  let inRepairAttempt = false;
  const usage = createUsageAggregator();
  const abortHandler = () => {
    void session.abort();
  };

  const settleParse = () => {
    try {
      const parsed = parseModelJson(text);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("AI 返回的内容不是 JSON 对象");
      }
      resultSent = true;
      emit({ type: "result", data: parsed as Record<string, unknown>, usage: usage.snapshot().filter((entry) => entry.provider !== "faux") });
    } catch (err) {
      parseFailed = true;
      parseError = err instanceof Error ? err.message : String(err);
    }
  };

  const unsubscribe = session.subscribe((event) => {
    if (event.type === "message_update") {
      const ae = event.assistantMessageEvent;
      if (ae?.type === "text_delta") {
        text += ae.delta;
        emit({ type: "delta", text: ae.delta });
      }
    }
    if (event.type === "message_end" && event.message?.role === "assistant") {
      const am = event.message as typeof event.message & { errorMessage?: string };
      lastStopReason = am.stopReason;
      lastErrorMessage = am.errorMessage;
      if (am.usage) {
        usage.add(
          {
            provider: am.provider,
            model: am.model,
            input: am.usage.input,
            output: am.usage.output,
            cacheRead: am.usage.cacheRead,
            cacheWrite: am.usage.cacheWrite,
            totalTokens: am.usage.totalTokens,
          },
          { stopReason: am.stopReason },
        );
      }
    }
    if (event.type === "agent_settled") {
      if (turnTimedOut || lastStopReason === "error") {
        sawError = true;
        // 修复回合失败时不覆盖原始解析错误，留给外层统一报 JSON 解析失败。
        if (!resultSent && !inRepairAttempt) {
          resultSent = true;
          emit({
            type: "error",
            message: turnTimedOut ? "AI 响应超时，请稍后重试" : (lastErrorMessage || "模型调用失败，请稍后重试"),
          });
        }
      } else if (!signal?.aborted) {
        settleParse();
      }
    }
  });

  signal?.addEventListener("abort", abortHandler, { once: true });

  emit({ type: "start", data: {} });
  emit({ type: "phase", phase: "generating", text: "正在生成简历内容" });

  if (runtime.kind === "faux") {
    runtime.prepareTask(task, input.fauxReplyOverride);
  }
  turnTimer = setTimeout(() => {
    turnTimedOut = true;
    void session.abort();
  }, config.turnTimeoutMs);

  try {
    const promptOptions = {
      expandPromptTemplates: false,
      ...(images?.length ? { images } : {}),
    };
    await session.prompt(message, promptOptions);
    // 仅在首次输出 JSON 解析失败且非上游报错/超时时，把错误喂回模型做一次有界修复。
    if (parseFailed && !resultSent && !sawError && !turnTimedOut && !signal?.aborted) {
      text = "";
      inRepairAttempt = true;
      try {
        await session.prompt(
          `你上一次的输出无法解析为 JSON（${parseError}）。请重新完成任务：` +
            `严格只输出一个 JSON 对象，以 { 开头、以 } 结尾，不要包含 markdown 代码围栏、注释或任何解释文字。`,
          { expandPromptTemplates: false },
        );
      } catch {
        // 吞掉修复回合异常，按解析失败兜底。
      } finally {
        inRepairAttempt = false;
      }
      if (!resultSent) {
        sawError = true;
        resultSent = true;
        emit({ type: "error", message: "AI 返回的内容无法解析为合法 JSON，请重试" });
      }
    }
  } catch (err) {
    sawError = true;
    const messageText = err instanceof Error ? err.message : String(err);
    if (!resultSent) {
      resultSent = true;
      emit({ type: "error", message: messageText || "AI 服务内部错误" });
    }
  } finally {
    if (turnTimer) clearTimeout(turnTimer);
    if (typeof signal?.removeEventListener === "function") {
      signal.removeEventListener("abort", abortHandler);
    }
    if (!resultSent) {
      resultSent = true;
      emit({ type: "error", message: "AI 任务未完成，请重试" });
    }
    unsubscribe();
    session.dispose();
    if (!sawError) {
      reportedUsage = usage.snapshot();
    }
  }
  return reportedUsage;
}
