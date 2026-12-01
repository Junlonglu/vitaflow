/**
 * ResumeFlow AI service HTTP entry point.
 *
 * A thin, single-purpose sidecar: it authenticates the FastAPI proxy with a
 * static token, runs one pi-agent session per request, and streams NDJSON
 * events back. It holds no state and can be scaled horizontally.
 */
import "dotenv/config";
import { installCachedLookup } from "./dns-lookup.js";
import { installOutboundFetchGuard } from "./ssrf.js";
// 必须在任何出站请求（DeepSeek、FastAPI 回调）发生前替换 dns.lookup
installCachedLookup();
// 给 BYOK 主机禁用重定向：公网域名 302 到内网时，这一次跳转不经过域名解析检查。
installOutboundFetchGuard();
import { join } from "node:path";
import { createHash, timingSafeEqual } from "node:crypto";
import express from "express";
import type { ImageContent } from "@earendil-works/pi-ai/compat";
import { modelEffortOf, readCatalog } from "./catalog.js";
import { runChat, runTask, type ChatRuntime } from "./agent.js";
import { reportUsage } from "./billing.js";
import { runHandler, sendEvent } from "./httpErrors.js";
import { loadConfig } from "./config.js";
import { createFauxRuntime } from "./faux.js";
import { appendSkillsToPrompt, buildContextPrompt, DEFAULT_SYSTEM_PROMPT, parseSkills, type AiServiceContext } from "./prompt.js";
import { registerCatalogRoutes } from "./routes/catalog.js";
import { noteRoutingFailure, noteRoutingSuccess, resolveRoutingGroup } from "./router.js";
import { acquireByokLease, createRealRuntime, parseByokOverride, registerByokModel, type ThinkingLevelSetting } from "./real.js";
import { appendSkillPrompt, extractSkillCommand, skillPromptBlock } from "./skills.js";
import { buildTaskPrompts, isTaskType } from "./taskPrompts.js";
import { createTurnTrace, reportTrace, versionTag, type TraceMeta } from "./trace.js";

const config = loadConfig();
const AGENT_DIR = join(process.cwd(), ".pi-agent");
const app = express();
const TOKEN_HEADERS = ["authorization", "x-ai-service-token"] as const;

function tokenMatches(provided: string | undefined): boolean {
  const expected = config.serviceToken.trim();
  const supplied = (provided || "").trim();
  if (!expected || !supplied) return false;
  // 哈希到固定 32 字节再比对：消除长度时序泄漏，并确保空/纯空格永远 fail-closed。
  const a = createHash("sha256").update(supplied).digest();
  const b = createHash("sha256").update(expected).digest();
  return timingSafeEqual(a, b);
}

function authorize(req: express.Request): boolean {
  for (const header of TOKEN_HEADERS) {
    const value = req.headers[header];
    if (typeof value === "string") {
      const candidate = header === "authorization" && value.toLowerCase().startsWith("bearer ")
        ? value.slice("bearer ".length)
        : value;
      if (tokenMatches(candidate)) return true;
    }
  }
  return false;
}

// 统一在 body 解析前拦截未授权请求：避免未认证调用方触发 32MB JSON 解析。
app.use("/v1", (req, res, next) => {
  if (!authorize(req)) {
    res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    return;
  }
  next();
});

// body 上限必须装得下「一次消息附图总量 base64 + 文本」。这个数字不是随便定的：
// 后端 ``core/contracts.py`` 声明了附图总量上限与文本上限，启动自检会核对
// 两边是否自洽（RF-044）。默认 32MB 对应 20MB 附图 + 8k 字符正文。
app.use(express.json({ limit: config.bodyLimitBytes }));

/** Coerce a request body's images into pi-agent ImageContent blocks, dropping junk. */
function parseImages(value: unknown): ImageContent[] | undefined {
  if (!Array.isArray(value)) return undefined;
  const images = value
    .filter((item) => item && typeof item === "object")
    .map((item) => {
      const candidate = item as { data?: unknown; mimeType?: unknown };
      if (
        typeof candidate.data !== "string" ||
        typeof candidate.mimeType !== "string" ||
        !candidate.mimeType.startsWith("image/")
      ) {
        return null;
      }
      return { type: "image" as const, data: candidate.data, mimeType: candidate.mimeType };
    })
    .filter((item): item is ImageContent => item !== null);
  return images.length ? images : undefined;
}

// （sendEvent / runHandler 见 httpErrors.ts：错误出口单独成模块，才能被单测
// 直接覆盖，而不必把整个 express 应用拉起来。）

// 健康检查只说明「进程能接请求」。不要在这里猜模型是否可用：曾经的
// `ready: provider === "faux"` 让 real 模式永远 false，看起来像模型配错了。
// 真实模型是否通，只能靠发一轮对话来判断。
// 也不回显 provider / mode：这个端点不需要令牌，而运行模式属于部署信息，
// 需要的话走受令牌保护的 /v1/catalog（provider_mode）。
app.get("/health", (_req, res) => {
  res.json({ status: "ok" });
});

// 契约自述：后端启动时读一次，确认「Node 回合总时长 ≤ 后端代理读超时」这条链
// 没被某一边的 env 改歪（RF-033）。放令牌后面，是因为它描述的是部署参数，
// 和 provider/mode 一样不属于公开信息。
app.get("/v1/contracts", (req, res) => {
  if (!authorize(req)) {
    res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    return;
  }
  res.json({
    turn_timeout_ms: config.turnTimeoutMs,
    body_limit_bytes: config.bodyLimitBytes,
    provider: config.provider,
  });
});

// ---------------------------------------------------------------------------
// Model catalog & BYOK remote-models routes (extracted to routes/catalog.ts)
// ---------------------------------------------------------------------------
/** Group refs are only meaningful in real mode; faux has a fixed single model. */
async function resolveGroupRef(
  res: express.Response,
  modelRef: string,
  sessionId?: number,
): Promise<string | null> {
  if (runtime.kind !== "real") {
    res.status(400).json({ type: "error", message: "faux 模式不支持路由组" });
    return null;
  }
  const catalog = await readCatalog(AGENT_DIR);
  const resolved = resolveRoutingGroup(catalog, runtime, modelRef, sessionId);
  if (resolved.error || !resolved.ref) {
    res.status(400).json({ type: "error", message: resolved.error ?? "路由组解析失败" });
    return null;
  }
  return resolved.ref;
}

async function platformThinkingLevel(modelRef: string): Promise<ThinkingLevelSetting | undefined> {
  try {
    const catalog = await readCatalog(AGENT_DIR);
    const effort = modelEffortOf(catalog, modelRef);
    return effort && effort !== "auto" ? effort : undefined;
  } catch (err) {
    console.error("[vitaflow-ai] 读取模型推理强度失败：", err);
    return undefined;
  }
}

let rebuildChain: Promise<void> = Promise.resolve();

/** Hot reload: serialize rebuilds so concurrent catalog mutations never apply out of order. */
async function rebuildRuntime(): Promise<void> {
  if (config.provider !== "real") return;
  const run = rebuildChain.then(async () => {
    runtime = await createRealRuntime(AGENT_DIR);
  });
  rebuildChain = run.then(
    () => undefined,
    () => undefined,
  );
  await run;
}

registerCatalogRoutes(app, { config, agentDir: AGENT_DIR, authorize, rebuildRuntime });

async function handleChat(req: express.Request, res: express.Response): Promise<void> {
  console.log(`[vitaflow-ai] chat request received`);
  if (!authorize(req)) {
    res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    return;
  }

  const message = typeof req.body?.message === "string" ? req.body.message.trim() : "";
  // Each uploaded image arrives as { data: <base64>, mimeType }; the FastAPI proxy
  // resolves the MinIO object into base64 so pi-agent can attach it natively.
  const images = parseImages(req.body?.images);
  // Text is required, matching the backend contract (the proxy only ever sends a
  // non-empty message; images are an accompanying attachment, not a substitute).
  if (!message) {
    res.status(400).json({ type: "error", message: "message 不能为空" });
    return;
  }
  // 快照本轮使用的 runtime 实例，避免目录热更新在 await 间隙替换全局 runtime 导致 BYOK 丢失。
  const turnRuntime = runtime;
  // pi model ref the proxy resolved from AiModelConfig.pi_model_ref (ticket 07).
  let modelRef = typeof req.body?.model === "string" && req.body.model.trim() ? req.body.model.trim() : undefined;
  // BYOK: register the user's own endpoint for this turn. The provider id is
  // derived from the config hash, so concurrent users never overwrite each
  // other's credentials. Faux/demo mode ignores overrides deliberately.
  const byok = parseByokOverride(req.body?.model_override);
  // BYOK reasoning strength is resolved into a pi thinkingLevel for this turn;
  // platform models keep their own default (medium when reasoning is supported).
  let thinkingLevel: ThinkingLevelSetting | undefined;
  let releaseByokLease: () => void = () => {};
  if (byok && turnRuntime.kind === "real") {
    const resolved = await registerByokModel(turnRuntime, byok);
    if (resolved.error) {
      res.status(400).json({ type: "error", message: resolved.error });
      return;
    }
    modelRef = resolved.modelRef;
    thinkingLevel = resolved.thinkingLevel;
    releaseByokLease = acquireByokLease(turnRuntime, modelRef);
  }
  try {
  // 路由组（magpie 的 routing groups）："group/<id>" 在选型时刻解析成具体成员，
  // 失败的成员进入冷却、后续轮次静默换人；本轮内不换上游（避免重复流式事件）。
  // requestedRef 保留原始组引用，供 FastAPI 按组配置结算积分。
  const sessionId = Number.isInteger(req.body?.session_id) ? (req.body.session_id as number) : null;
  let requestedRef: string | undefined;
  if (modelRef?.startsWith("group/")) {
    const memberRef = await resolveGroupRef(res, modelRef, sessionId ?? undefined);
    if (!memberRef) return;
    requestedRef = modelRef;
    modelRef = memberRef;
  }
  // 平台模型：管理后台给这个模型配过推理强度就按它跑；BYOK 的档位来自用户
  // 自己那份配置，这里不再覆盖。
  if (!byok && !thinkingLevel && turnRuntime.kind === "real" && modelRef) {
    thinkingLevel = await platformThinkingLevel(modelRef);
  }
  console.log(`[vitaflow-ai] model=${modelRef ?? "-"} thinking=${thinkingLevel ?? "default"}`);
  const context: AiServiceContext | null =
    typeof req.body?.context === "object" && req.body.context !== null ? req.body.context : null;
  const userId = Number.isInteger(req.body?.user_id) ? req.body.user_id : 0;
  const resumeId = Number.isInteger(req.body?.resume_id) ? req.body.resume_id : 0;
  // 回合票据（RF-008）：后端签发，绑定「用户 + 简历 + 消息」。原样回送，不解析、
  // 不校验——校验权在后端，Node 只是个搬运工。空串表示本轮没有身份。
  const turnTicket = typeof req.body?.turn_ticket === "string" ? req.body.turn_ticket : "";
  // 技能：用户点了技能卡或输入 /名称 时，直接在这一轮把方法注入系统提示词，
  // 用户消息换成参数（无参数则用技能自带的默认请求）。没有技能前缀时按自然语言处理，
  // 模型仍可自己调用 use_skill 取用。
  const skillCommand = extractSkillCommand(message);
  const userMessage = skillCommand ? skillCommand.args || skillCommand.skill.ask : message;
  const skills = parseSkills(req.body?.skills);
  // 章节顺序统一由 buildContextPrompt 决定：常驻规则 → 字段结构（部署内恒定）→
  // 用户写作偏好 → 本轮技能正文 → 简历 → 摘要 → 历史 → 待确认。技能正文与偏好
  // 都作为 options 传入而不是预先拼进 basePrompt，否则会排到字段结构之前。
  const overridePrompt =
    typeof req.body?.system_prompt === "string" && req.body.system_prompt.trim() ? req.body.system_prompt : "";
  const systemPrompt = overridePrompt
    ? appendSkillsToPrompt(
        skillCommand ? appendSkillPrompt(overridePrompt, skillCommand.skill) : overridePrompt,
        skills,
      )
    : buildContextPrompt(DEFAULT_SYSTEM_PROMPT, context, {
        skills,
        skillBody: skillCommand ? skillPromptBlock(skillCommand.skill) : "",
      });

  // ---- 轨迹（P0, docs/ai/ai-trajectory.md）：一段回合只记结构，不记内容。
  // 版本 hash 落在三段稳定文本上，而不是 systemPrompt 全文 —— 全文含当前简历，
  // 每轮都变，hash 它等于没有版本概念。
  const resumeChars = context?.resume?.data ? JSON.stringify(context.resume.data).length : 0;
  const historyTurns = Array.isArray(context?.history) ? context.history.length : 0;
  const modelRefParts = (modelRef ?? "").split("/");
  const triggerRaw = typeof req.body?.trigger === "string" ? req.body.trigger : "";
  const trigger: TraceMeta["trigger"] =
    triggerRaw === "skill_command" || triggerRaw === "free_text" || triggerRaw === "regenerate" || triggerRaw === "question_answer"
      ? triggerRaw
      : skillCommand
        ? "skill_command"
        : "free_text";
  // 被回复的用户消息 id：轨迹与计费都用它做「回合」的标识。计费侧靠它判重，
  // 同一条上报重试不会二次建任务、二次扣点（RF-007）。
  const turnId = Number.isInteger(req.body?.turn_id) ? (req.body.turn_id as number) : null;
  const turnTrace = createTurnTrace({
    user_id: userId,
    resume_id: resumeId,
    // 后端转发时带上被回复的用户消息 id 与会话 id，轨迹才能和消息表对上。
    turn_id: turnId,
    session_id: sessionId,
    trigger,
    skill: skillCommand ? { id: skillCommand.skill.id, name: skillCommand.skill.name } : null,
    versions: {
      rules: versionTag("r", overridePrompt || DEFAULT_SYSTEM_PROMPT),
      schema: versionTag("s", (context?.resume_fields ?? "").trim()),
      skill: skillCommand?.skill.id ?? null,
      prompt_chars: systemPrompt.length,
      agent: `ai-service@${process.env.npm_package_version ?? "0.1.0"}`,
    },
    model: {
      provider: runtime.kind === "faux" ? "faux" : modelRefParts[0] || "unknown",
      model: runtime.kind === "faux" ? runtime.model?.id ?? "faux" : modelRefParts.slice(1).join("/") || "unknown",
      thinking: thinkingLevel ?? (runtime.kind === "faux" ? "off" : "default"),
    },
    context: {
      resume_chars: resumeChars,
      history_turns: historyTurns,
      summary_chars: (context?.context_summary ?? "").length,
      skills_declared: skills.length,
    },
    input: { chars: userMessage.length, attachments: images?.length ?? 0 },
  });

  res.status(200);
  res.setHeader("Content-Type", "application/x-ndjson; charset=utf-8");
  res.setHeader("Cache-Control", "no-cache, no-transform");
  res.setHeader("X-Accel-Buffering", "no");
  res.flushHeaders();

  const controller = new AbortController();
  // Node 22 在 res.end() 正常结束后也会触发 close：仅在未正常写完时视作客户端断开。
  res.on("close", () => {
    if (!res.writableFinished) controller.abort();
  });

  const outcome = await runChat(
    {
      message: userMessage,
      systemPrompt,
      config,
      runtime: turnRuntime,
      modelRef,
      userId,
      resumeId,
      turnTicket,
      sessionId: sessionId ?? undefined,
      images,
      thinkingLevel,
      // 技能正文已经进了提示词；把技能本身也告诉 agent，好让对话里出现
      // 一行「加载技能「诊断」」——与模型自己调 use_skill 时完全同构。
      ...(skillCommand ? { skill: { id: skillCommand.skill.id, name: skillCommand.skill.name } } : {}),
      trace: turnTrace,
    },
    (event) => sendEvent(res, event),
    controller.signal,
  );
  const clientAborted = controller.signal.aborted;
  res.end();
  // 路由记录：失败给成员上冷却，成功清除冷却并刷新会话粘性成员。
  if (requestedRef) {
    if (outcome.failed) noteRoutingFailure(modelRef);
    else noteRoutingSuccess(sessionId ?? undefined, modelRef);
  }
  const feature = skillCommand?.skill.id ?? "chat";
  const reportDeps = {
    fetch: globalThis.fetch,
    fastapiBaseUrl: config.fastapiBaseUrl,
    serviceToken: config.serviceToken,
    turnTicket,
  };
  const tracePayload = turnTrace.snapshot();
  if (tracePayload) await reportTrace(reportDeps, tracePayload);
  const billableUsage = outcome.usage.filter((entry) => entry.provider !== "faux");
  if (billableUsage.length) {
    try {
      const ok = await reportUsage(reportDeps, {
        user_id: userId,
        resume_id: resumeId,
        turn_id: turnId ?? undefined,
        usage: billableUsage,
        feature,
        tool_calls: outcome.toolCalls,
        tool_quality: outcome.toolQuality,
        turn_timing: outcome.timing,
        requested_ref: requestedRef,
      });
      if (!ok) console.error("[vitaflow-ai] usage report rejected by FastAPI");
    } catch (err) {
      console.error("[vitaflow-ai] usage report failed:", err);
    }
  } else if (outcome.failed && turnRuntime.kind !== "faux" && !clientAborted) {
    // Failed turn: report it so the admin success rate sees real failures.
    // Client-initiated aborts (user closed the page) are not model failures
    // and stay unrecorded, matching the legacy no-refund-needed rule.
    try {
      const ok = await reportUsage(reportDeps, {
        user_id: userId,
        resume_id: resumeId,
        turn_id: turnId ?? undefined,
        usage: [],
        feature,
        tool_calls: outcome.toolCalls,
        status: "failed",
        error_message: outcome.error,
        tool_quality: outcome.toolQuality,
        turn_timing: outcome.timing,
        requested_ref: requestedRef,
      });
      if (!ok) console.error("[vitaflow-ai] failure report rejected by FastAPI");
    } catch (err) {
      console.error("[vitaflow-ai] failure report failed:", err);
    }
  }
  } finally {
    releaseByokLease();
  }
}

app.post("/v1/chat", (req, res) => void runHandler("chat", res, () => handleChat(req, res)));

// One-shot task endpoint (ticket 09): generate/import. The prompt lives here
// (taskPrompts.ts); FastAPI only sends the parsed input payload. Usage rides the
// result event — FastAPI settles the task synchronously, so unlike /v1/chat there
// is deliberately NO reportUsage callback (avoids task_type hardcoding and the
// import resume_id race).
async function handleTask(req: express.Request, res: express.Response): Promise<void> {
  if (!authorize(req)) {
    res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    return;
  }
  const task = req.body?.task;
  if (!isTaskType(task)) {
    res.status(400).json({ type: "error", message: "task 必须是 generate_resume、import_resume 或 chat_summary" });
    return;
  }
  const inputPayload = req.body?.input;
  if (!inputPayload || typeof inputPayload !== "object" || Array.isArray(inputPayload)) {
    res.status(400).json({ type: "error", message: "input 不能为空" });
    return;
  }
  const modelRef = typeof req.body?.model === "string" && req.body.model.trim() ? req.body.model.trim() : undefined;
  // 路由组同样支持一次性任务，但没有会话概念，不做粘性（每次任务独立选型）。
  let taskModelRef = modelRef;
  let requestedTaskRef: string | undefined;
  if (taskModelRef?.startsWith("group/")) {
    const memberRef = await resolveGroupRef(res, taskModelRef);
    if (!memberRef) return;
    requestedTaskRef = taskModelRef;
    taskModelRef = memberRef;
  }
  const images = parseImages(req.body?.images);
  const { systemPrompt, message } = buildTaskPrompts(task, {
    ...inputPayload,
    has_images: Boolean(images?.length),
  });

  res.status(200);
  res.setHeader("Content-Type", "application/x-ndjson; charset=utf-8");
  res.setHeader("Cache-Control", "no-cache, no-transform");
  res.setHeader("X-Accel-Buffering", "no");
  res.flushHeaders();

  const controller = new AbortController();
  res.on("close", () => {
    if (!res.writableFinished) controller.abort();
  });

  const turnRuntime = runtime;
  let taskSawError = false;
  await runTask(
    { task, message, systemPrompt, config, runtime: turnRuntime, modelRef: taskModelRef, images },
    (event) => {
      if (event.type === "error") taskSawError = true;
      sendEvent(res, event);
    },
    controller.signal,
  );
  if (requestedTaskRef && taskModelRef) {
    if (taskSawError) noteRoutingFailure(taskModelRef);
    else noteRoutingSuccess(undefined, taskModelRef);
  }
  res.end();
}

app.post("/v1/task", (req, res) => void runHandler("task", res, () => handleTask(req, res)));

// 同步抛错 / 显式 next(err) 的兜底。必须注册在所有路由之后：Express 只把
// 错误交给它之前注册的中间件。之前完全没有错误中间件，未捕获的错误会落到
// Express 的默认处理器，响应体是 HTML 堆栈，FastAPI 侧解析不出来。
app.use((err: unknown, _req: express.Request, res: express.Response, _next: express.NextFunction) => {
  const errObj = err as { status?: number; statusCode?: number; type?: string };
  if (res.headersSent) {
    res.end();
    return;
  }
  if (errObj?.type === "entity.too.large" || errObj?.status === 413 || errObj?.statusCode === 413) {
    res.status(413).json({ type: "error", message: "请求体超过大小限制" });
    return;
  }
  if (errObj?.type === "entity.parse.failed" || errObj?.status === 400 || errObj?.statusCode === 400) {
    res.status(400).json({ type: "error", message: "请求体不是合法 JSON" });
    return;
  }
  console.error("[vitaflow-ai] unhandled express error:", err);
  res.status(500).json({ type: "error", message: "AI 服务内部错误" });
});

// async 路由已经经 runHandler 收口，能走到这里的是没被 await 的拒绝（后台
// 任务、事件回调）。只记日志不退出：进程本身还健康，杀掉它会连带切断所有
// 在途回合。真正不可恢复的错误走下面的 uncaughtException。
process.on("unhandledRejection", (reason) => {
  console.error("[vitaflow-ai] unhandled promise rejection:", reason);
});

process.on("uncaughtException", (err) => {
  console.error("[vitaflow-ai] uncaught exception, shutting down:", err);
  process.exit(1);
});

let runtime: ChatRuntime;

async function main() {
  runtime = config.provider === "real" ? await createRealRuntime(AGENT_DIR) : await createFauxRuntime();
  const server = app.listen(config.port, () => {
    console.log(`[vitaflow-ai] listening on :${config.port} provider=${config.provider}`);
  });
  let shuttingDown = false;
  const shutdown = (sig: string) => {
    if (shuttingDown) return;
    shuttingDown = true;
    console.log(`[vitaflow-ai] received ${sig}, closing gracefully...`);
    server.close(() => process.exit(0));
    setTimeout(() => process.exit(1), 15_000).unref();
  };
  process.on("SIGTERM", () => shutdown("SIGTERM"));
  process.on("SIGINT", () => shutdown("SIGINT"));
}

main().catch((err) => {
  console.error("[vitaflow-ai] failed to start:", err);
  process.exit(1);
});
