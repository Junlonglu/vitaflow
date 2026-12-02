import { SECTION_LABELS } from "./resume.js";

export type TraceKind = "tool" | "skill";

export interface ToolTraceEntry {
  id: string;
  name: string;
  label: string;
  kind?: TraceKind;
  status: "start" | "end";
  ok?: boolean;
  detail?: string;
  category?: string;
  duration_ms?: number;
}

/** 写入 AiTask 事实表的无内容质量摘要（删除简历后仍保留），不得包含简历正文或成功摘要。 */
export interface ToolQualityStep {
  name: string;
  status: "end";
  ok: boolean;
  duration_ms?: number;
  category?: string;
  /** 仅在 ok=false 时保留校验失败原因，用于后台按原因聚类。 */
  reason?: string;
}

// 截断至 50 步避免超长回合导致计费上报 422；排除技能行，只统计真实工具执行。
export function toolQualitySteps(trace: ToolTraceEntry[]): ToolQualityStep[] {
  return trace
    .filter((entry) => entry.status === "end" && (entry.kind ?? "tool") === "tool")
    .slice(0, 50)
    .map((entry) => ({
      name: entry.name,
      status: "end" as const,
      ok: entry.ok === true,
      ...(typeof entry.duration_ms === "number" ? { duration_ms: entry.duration_ms } : {}),
      ...(entry.category ? { category: entry.category } : {}),
      ...(entry.ok === false && entry.detail ? { reason: clampText(entry.detail, 40) } : {}),
    }));
}

function clamp(text: string, max = 12): string {
  const clean = text.replace(/[\s「」]+/g, "").trim();
  return clean.length > max ? `${clean.slice(0, max)}…` : clean;
}

function sectionLabel(key: string): string {
  return SECTION_LABELS[key] ?? clamp(key);
}

function changeLabels(raw: unknown, max = 3): { labels: string[]; items: number } {
  const changes = Array.isArray(raw) ? raw : [];
  const labels: string[] = [];
  let items = 0;
  for (const change of changes) {
    const section = String((change as Record<string, unknown> | undefined)?.section ?? "");
    const list = (change as Record<string, unknown> | undefined)?.items;
    if (Array.isArray(list)) items += list.length;
    const label = section ? sectionLabel(section) : "";
    if (label && !labels.includes(label)) labels.push(label);
  }
  const shown = labels.slice(0, max);
  if (labels.length > max) shown.push("…");
  return { labels: shown, items };
}

export function skillTraceEntry(skill: { id: string; name: string }): ToolTraceEntry {
  return {
    id: `skill-${skill.id}`,
    // 与模型自行调用 use_skill 共用 name，保证两条路径 UI 展示一致。
    name: "use_skill",
    kind: "skill",
    label: `加载技能「${skill.name}」`,
    status: "end",
    ok: true,
  };
}

export function toolStepLabel(toolName: string, args: unknown): string {
  const raw = (args ?? {}) as Record<string, unknown>;
  switch (toolName) {
    case "update_resume": {
      const library = Array.isArray(raw.from_library) ? raw.from_library.length : 0;
      if (library && !Array.isArray(raw.changes)) return `从信息库导入 ${library} 条`;
      const { labels, items } = changeLabels(raw.changes);
      if (!labels.length) return "修改简历";
      const scope = labels.join("、");
      return items ? `修改${scope}（${items} 条）` : `修改${scope}`;
    }
    case "ask_user": {
      const questions = Array.isArray(raw.questions) ? raw.questions.length : 0;
      return questions ? `向你确认 ${questions} 件事` : "向你确认信息";
    }
    case "search_library": {
      const query = clamp(String(raw.query ?? ""), 16);
      return query ? `检索信息库「${query}」` : "检索信息库";
    }
    case "save_library": {
      const items = Array.isArray(raw.items) ? raw.items.length : 0;
      return items ? `整理 ${items} 条信息到信息库` : "整理信息到信息库";
    }
    case "use_skill": {
      const name = clamp(String(raw.name ?? ""), 20);
      return name ? `加载技能「${name}」` : "加载技能";
    }
    case "web_search": {
      const query = clamp(String(raw.query ?? ""), 20);
      return query ? `联网搜索「${query}」` : "联网搜索";
    }
    default:
      return toolName;
  }
}

function clampText(text: string, max = 60): string {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > max ? `${clean.slice(0, max)}…` : clean;
}

function firstText(result: unknown): string {
  const content = (result as { content?: Array<{ type?: string; text?: string }> } | null)?.content;
  const hit = Array.isArray(content) ? content.find((item) => item?.type === "text" && item.text) : undefined;
  return hit?.text ?? "";
}

export function toolStepEnd(toolName: string, result: unknown, isError: boolean): { ok: boolean; detail?: string; category?: string } {
  const details = (result as { details?: Record<string, unknown> } | null)?.details ?? {};
  if (isError) {
    return { ok: false, detail: clampText(firstText(result)) || "执行出错" };
  }
  if (details.ok === false) {
    const reason = typeof details.reason === "string" ? details.reason : firstText(result);
    const category = typeof details.category === "string" ? details.category : undefined;
    return { ok: false, detail: clampText(reason) || "校验未通过", ...(category ? { category } : {}) };
  }
  if (toolName === "update_resume") {
    const suggestions = Array.isArray(details.suggestions) ? (details.suggestions as string[]) : [];
    return { ok: true, detail: clampText(suggestions[0] ?? "已生成待确认修改", 48) };
  }
  if (toolName === "ask_user") {
    const questions = Array.isArray(details.questions) ? details.questions : [];
    return { ok: true, detail: questions.length ? `已提出 ${questions.length} 个问题` : "等待用户回答" };
  }
  if (toolName === "search_library") {
    const items = Array.isArray(details.items) ? details.items : [];
    return { ok: true, detail: items.length ? `找到 ${items.length} 条相关信息` : "没有匹配的信息" };
  }
  if (toolName === "save_library") {
    const pending = Array.isArray(details.pending_info_fragments) ? details.pending_info_fragments : [];
    return { ok: true, detail: pending.length ? `整理出 ${pending.length} 条待确认信息` : "没有可保存的信息" };
  }
  if (toolName === "web_search") {
    const count = typeof details.count === "number" ? details.count : 0;
    return { ok: true, detail: count ? `已检索到 ${count} 条结果` : "未检索到相关结果" };
  }
  return { ok: true };
}
