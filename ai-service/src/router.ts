// 仅做选型期 failover + 会话粘性（保厂商前缀缓存）；刻意不做回合中途换上游，避免重复推送已发出的流式事件。
import type { CatalogFile, CatalogRoutingGroup } from "./catalog.js";
import type { RealRuntime } from "./real.js";

export type RoutingStrategy = "order" | "rotate" | "usage";

export interface ResolvedMember {
  ref?: string;
  error?: string;
}

const FAILURE_COOLDOWN_MS = 5 * 60_000;
const STICKY_TTL_MS = 30 * 60_000;
const MAX_STICKY_SESSIONS = 2_000;

const memberFailureUntil = new Map<string, number>();
const stickyBySession = new Map<number, { ref: string; at: number }>();

function setSticky(sessionId: number, ref: string, now: number): void {
  if (stickyBySession.size >= MAX_STICKY_SESSIONS && !stickyBySession.has(sessionId)) {
    for (const [id, entry] of stickyBySession) {
      if (now - entry.at >= STICKY_TTL_MS) stickyBySession.delete(id);
    }
    if (stickyBySession.size >= MAX_STICKY_SESSIONS) {
      const oldest = stickyBySession.keys().next().value;
      if (oldest !== undefined) stickyBySession.delete(oldest);
    }
  }
  stickyBySession.delete(sessionId);
  stickyBySession.set(sessionId, { ref, at: now });
}
const rotateCursor = new Map<string, number>();
const memberUsageCount = new Map<string, number>();

export function resetRoutingState(): void {
  memberFailureUntil.clear();
  stickyBySession.clear();
  rotateCursor.clear();
  memberUsageCount.clear();
}

function memberExists(runtime: RealRuntime, ref: string): boolean {
  const slash = ref.indexOf("/");
  if (slash <= 0) return false;
  return Boolean(runtime.modelRuntime.getModel(ref.slice(0, slash), ref.slice(slash + 1)));
}

function isCooling(ref: string, now: number): boolean {
  const until = memberFailureUntil.get(ref);
  return until !== undefined && until > now;
}

function pickByStrategy(groupId: string, strategy: RoutingStrategy, candidates: string[]): string {
  if (!candidates.length) return "";
  if (strategy === "rotate") {
    const cursor = rotateCursor.get(groupId) ?? 0;
    rotateCursor.set(groupId, cursor + 1);
    return candidates[cursor % candidates.length];
  }
  if (strategy === "usage") {
    return [...candidates].sort((a, b) => (memberUsageCount.get(a) ?? 0) - (memberUsageCount.get(b) ?? 0))[0];
  }
  return candidates[0];
}

export function findRoutingGroup(catalog: CatalogFile, groupId: string): CatalogRoutingGroup | undefined {
  return (catalog.routing_groups || []).find((group) => group.id === groupId);
}

export function resolveRoutingGroup(
  catalog: CatalogFile,
  runtime: RealRuntime,
  ref: string,
  sessionId?: number,
  now: number = Date.now(),
): ResolvedMember {
  const groupId = ref.startsWith("group/") ? ref.slice("group/".length) : "";
  const group = groupId ? findRoutingGroup(catalog, groupId) : undefined;
  if (!group) return { error: `路由组 ${ref} 不在 models.json 中` };

  const existing = group.members.filter((member) => memberExists(runtime, member));
  if (!existing.length) {
    return { error: `路由组 ${group.id} 的成员都没有可用模型，请检查模型目录` };
  }
  if (sessionId !== undefined && sessionId > 0) {
    const sticky = stickyBySession.get(sessionId);
    if (sticky && now - sticky.at < STICKY_TTL_MS && existing.includes(sticky.ref) && !isCooling(sticky.ref, now)) {
      memberUsageCount.set(sticky.ref, (memberUsageCount.get(sticky.ref) ?? 0) + 1);
      return { ref: sticky.ref };
    }
  }
  const candidates = existing.filter((member) => !isCooling(member, now));
  const picked = pickByStrategy(group.id, group.strategy, candidates.length ? candidates : existing);
  if (!picked) return { error: `路由组 ${group.id} 没有可用成员` };
  memberUsageCount.set(picked, (memberUsageCount.get(picked) ?? 0) + 1);
  if (sessionId !== undefined && sessionId > 0) {
    setSticky(sessionId, picked, now);
  }
  return { ref: picked };
}

export function noteRoutingFailure(ref: string, now: number = Date.now()): void {
  if (ref.startsWith("group/")) return;
  memberFailureUntil.set(ref, now + FAILURE_COOLDOWN_MS);
}

export function noteRoutingSuccess(sessionId: number | undefined, ref: string, now: number = Date.now()): void {
  if (ref.startsWith("group/")) return;
  memberFailureUntil.delete(ref);
  if (sessionId !== undefined && sessionId > 0) {
    setSticky(sessionId, ref, now);
  }
}
