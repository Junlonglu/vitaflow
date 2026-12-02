// BYOK 出站 SSRF 防护（不拦截平台自托管内网 provider）：
// 1. assertPublicTarget：每轮注册前解析并登记主机；2. dns-lookup 拨号期复核（防 DNS rebinding）；
// 3. installOutboundFetchGuard：对已登记主机禁用重定向（防 302 跳内网）。
import { promises as dnsPromises } from "node:dns";

const guardedHosts = new Set<string>();

const IPV4_RE = /^\d{1,3}(?:\.\d{1,3}){3}$/;

function isPrivateIpv4Octets(a: number, b: number, c: number, d: number): boolean {
  if ([a, b, c, d].some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return true;
  if (a === 0 || a === 10 || a === 127) return true;
  if (a === 100 && b >= 64 && b <= 127) return true; // CGNAT / 阿里云元数据 100.100.100.200
  if (a === 169 && b === 254) return true; // link-local，含云元数据 169.254.169.254
  if (a === 172 && b >= 16 && b <= 31) return true;
  if (a === 192 && b === 0 && (c === 0 || c === 2)) return true;
  if (a === 192 && b === 168) return true;
  if (a === 198 && (b === 18 || b === 19)) return true; // benchmark 198.18.0.0/15
  if (a === 198 && b === 51 && c === 100) return true;
  if (a === 203 && b === 0 && c === 113) return true;
  if (a >= 224) return true; // 组播 + 保留
  return false;
}

/** 将 IPv6 文本规范解析为 8 个 16-bit hextet；不合法返回 null。 */
function parseIpv6Groups(raw: string): number[] | null {
  const withoutZone = raw.split("%", 1)[0];
  let input = withoutZone;
  // 处理末尾嵌入式点分 IPv4（如 ::ffff:127.0.0.1）
  const lastColon = input.lastIndexOf(":");
  if (lastColon >= 0 && input.slice(lastColon + 1).includes(".")) {
    const v4Part = input.slice(lastColon + 1);
    if (!IPV4_RE.test(v4Part)) return null;
    const octets = v4Part.split(".").map((part) => Number(part));
    if (octets.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return null;
    const hi = ((octets[0] << 8) | octets[1]).toString(16);
    const lo = ((octets[2] << 8) | octets[3]).toString(16);
    input = `${input.slice(0, lastColon + 1)}${hi}:${lo}`;
  }
  const halves = input.split("::");
  if (halves.length > 2) return null;
  const parseSide = (side: string): number[] | null => {
    if (!side) return [];
    const parts = side.split(":");
    const nums: number[] = [];
    for (const part of parts) {
      if (!/^[0-9a-f]{1,4}$/.test(part)) return null;
      nums.push(Number.parseInt(part, 16));
    }
    return nums;
  };
  const left = parseSide(halves[0]);
  if (!left) return null;
  if (halves.length === 1) {
    return left.length === 8 ? left : null;
  }
  const right = parseSide(halves[1]);
  if (!right) return null;
  const missing = 8 - left.length - right.length;
  if (missing < 1) return null;
  return [...left, ...new Array<number>(missing).fill(0), ...right];
}

/** 私有 / 保留 / 元数据地址。只判「不能去的」，不判「能去的」。 */
export function isPrivateAddress(address: string): boolean {
  const raw = (address || "").trim().toLowerCase().replace(/^\[|\]$/g, "");
  if (!raw) return true;
  if (IPV4_RE.test(raw)) {
    const [a, b, c, d] = raw.split(".").map((part) => Number(part));
    return isPrivateIpv4Octets(a, b, c, d);
  }
  const groups = parseIpv6Groups(raw);
  if (!groups) return true; // 无法解析的地址按不安全拒绝（fail-closed）
  const [g0, g1, g2, g3, g4, g5, g6, g7] = groups;
  const allZeroHead = g0 === 0 && g1 === 0 && g2 === 0 && g3 === 0 && g4 === 0;
  // ::/128 (unspecified) 与 ::1/128 (loopback)
  if (allZeroHead && g5 === 0 && g6 === 0 && (g7 === 0 || g7 === 1)) return true;
  // IPv4-mapped (::ffff:0:0/96) 与 deprecated IPv4-compatible (::/96)
  if (allZeroHead && (g5 === 0xffff || g5 === 0)) {
    return isPrivateIpv4Octets(g6 >> 8, g6 & 0xff, g7 >> 8, g7 & 0xff);
  }
  // NAT64 well-known prefix 64:ff9b::/96
  if (g0 === 0x0064 && g1 === 0xff9b && g2 === 0 && g3 === 0 && g4 === 0 && g5 === 0) {
    return isPrivateIpv4Octets(g6 >> 8, g6 & 0xff, g7 >> 8, g7 & 0xff);
  }
  // 6to4 (2002::/16) — 内嵌 IPv4 在 g1, g2
  if (g0 === 0x2002) {
    return isPrivateIpv4Octets(g1 >> 8, g1 & 0xff, g2 >> 8, g2 & 0xff);
  }
  // Teredo (2001:0000::/32)、Discard-Only (0100::/64)、Documentation (2001:db8::/32)
  if (g0 === 0x2001 && (g1 === 0x0000 || g1 === 0x0db8)) return true;
  if (g0 === 0x0100 && g1 === 0 && g2 === 0 && g3 === 0) return true;
  // ULA (fc00::/7)、Link-local (fe80::/10)、Site-local (fec0::/10)、Multicast (ff00::/8)
  if ((g0 & 0xfe00) === 0xfc00) return true;
  if ((g0 & 0xffc0) === 0xfe80) return true;
  if ((g0 & 0xffc0) === 0xfec0) return true;
  if ((g0 & 0xff00) === 0xff00) return true;
  return false;
}

/** 区分「策略拒绝」与「解析失败」，避免 dns-lookup 在策略拒绝时回落未过滤的 systemLookup。 */
export class BlockedTargetError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "BlockedTargetError";
  }
}

const MAX_GUARDED_HOSTS = 2000;

export function guardHost(hostname: string): void {
  const name = (hostname || "").trim().toLowerCase();
  if (!name) return;
  if (guardedHosts.has(name)) return;
  if (guardedHosts.size >= MAX_GUARDED_HOSTS) {
    const oldest = guardedHosts.values().next().value;
    if (oldest) guardedHosts.delete(oldest);
  }
  guardedHosts.add(name);
}

export function isGuardedHost(hostname: string): boolean {
  return guardedHosts.has((hostname || "").trim().toLowerCase());
}

export function resetGuardedHosts(): void {
  guardedHosts.clear();
}

export interface TargetCheck {
  ok: boolean;
  host: string;
  addresses: string[];
  error?: string;
}

let resolveTarget: (hostname: string) => Promise<string[]> = defaultResolve;

export function setTargetResolver(fn: (hostname: string) => Promise<string[]>) {
  resolveTarget = fn;
}

export function resetTargetResolver() {
  resolveTarget = defaultResolve;
}

async function defaultResolve(hostname: string): Promise<string[]> {
  if (IPV4_RE.test(hostname) || hostname.includes(":")) return [hostname];
  // 绕过被替换的 dns.lookup，拿到未过滤的真实解析结果再校验。
  const results = await Promise.allSettled([
    dnsPromises.resolve4(hostname),
    dnsPromises.resolve6(hostname),
  ]);
  const addresses: string[] = [];
  for (const result of results) {
    if (result.status === "fulfilled") addresses.push(...result.value);
  }
  if (!addresses.length) {
    const looked = await dnsPromises.lookup(hostname, { all: true }).catch(() => [] as { address: string }[]);
    addresses.push(...looked.map((item) => item.address));
  }
  return addresses;
}

export async function assertPublicTarget(rawUrl: string): Promise<TargetCheck> {
  let url: URL;
  try {
    url = new URL(rawUrl);
  } catch {
    return { ok: false, host: "", addresses: [], error: "接入地址不是合法的 URL" };
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    return { ok: false, host: url.hostname, addresses: [], error: "接入地址必须以 http(s):// 开头" };
  }
  const host = url.hostname.replace(/^\[|\]$/g, "");
  if (host === "localhost" || host.endsWith(".localhost")) {
    return { ok: false, host, addresses: [], error: "接入地址不能是 localhost" };
  }
  const addresses = await resolveTarget(host);
  if (!addresses.length) {
    return { ok: false, host, addresses, error: `接入地址的域名无法解析：${host}` };
  }
  // 任一解析结果落在内网即拒绝，防止 DNS 轮询公私混杂绕过。
  const bad = addresses.find((address) => isPrivateAddress(address));
  if (bad) {
    return {
      ok: false,
      host,
      addresses,
      error: `接入地址指向内网（${bad}），自定义模型不能访问私有网络`,
    };
  }
  guardHost(host);
  return { ok: true, host, addresses };
}

let installed = false;

export function redirectGuardInit(input: unknown, init?: RequestInit): RequestInit | undefined {
  try {
    const raw =
      typeof input === "string" ? input : input instanceof URL ? input.toString() : (input as { url?: string })?.url ?? "";
    const host = new URL(raw).hostname.replace(/^\[|\]$/g, "").toLowerCase();
    if (guardedHosts.has(host)) {
      return { ...(init ?? {}), redirect: "error" };
    }
  } catch {
    // 非法 URL 交给原始 fetch 报错。
  }
  return init;
}

export function installOutboundFetchGuard(): void {
  if (installed) return;
  installed = true;
  const original = globalThis.fetch;
  globalThis.fetch = ((input, init) => original(input, redirectGuardInit(input, init))) as typeof globalThis.fetch;
}
