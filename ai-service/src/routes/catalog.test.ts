import assert from "node:assert/strict";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, it } from "node:test";
import express from "express";
import { mutateCatalog } from "../catalog.js";
import { loadConfig } from "../config.js";
import { resetModelsDevCache } from "../modelsdev.js";
import { resetGuardedHosts, resetTargetResolver, setTargetResolver } from "../ssrf.js";
import { registerCatalogRoutes } from "./catalog.js";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

interface TestServer {
  base: string;
  dir: string;
  close: () => Promise<void>;
}

async function startCatalogServer(options?: {
  provider?: "real" | "faux";
  authorize?: (req: express.Request) => boolean;
  rebuildRuntime?: () => Promise<void>;
  seed?: (dir: string) => Promise<void>;
}): Promise<TestServer> {
  const dir = await mkdtemp(join(tmpdir(), "vitaflow-catalog-route-test-"));
  if (options?.seed) {
    await options.seed(dir);
  }
  const app = express();
  app.use(express.json());
  const config = { ...loadConfig(), provider: options?.provider ?? ("real" as const) };
  registerCatalogRoutes(app, {
    config,
    agentDir: dir,
    authorize: options?.authorize ?? (() => true),
    rebuildRuntime: options?.rebuildRuntime ?? (async () => undefined),
  });
  const server = await new Promise<ReturnType<typeof app.listen>>((resolve) => {
    const s = app.listen(0, "127.0.0.1", () => resolve(s));
  });
  const { port } = server.address() as AddressInfo;
  return {
    base: `http://127.0.0.1:${port}`,
    dir,
    close: async () => {
      await new Promise<void>((resolve) => server.close(() => resolve()));
      await rm(dir, { recursive: true, force: true });
    },
  };
}

async function withExternalFetchStub(
  localBase: string,
  stub: (url: string, init?: RequestInit) => Promise<Response>,
  fn: () => Promise<void>,
): Promise<void> {
  const original = globalThis.fetch;
  globalThis.fetch = (async (input: string | URL | Request, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    if (url.startsWith(localBase)) {
      return original(input, init);
    }
    return stub(url, init);
  }) as unknown as typeof fetch;
  try {
    await fn();
  } finally {
    globalThis.fetch = original;
  }
}

describe("POST /v1/catalog/remote-models security", () => {
  it("rejects different-origin base_url without leaking saved.apiKey", async () => {
    const srv = await startCatalogServer({
      seed: async (dir) => {
        await mutateCatalog(dir, (catalog) => {
          catalog.providers["deepseek"] = {
            name: "DeepSeek",
            baseUrl: "https://api.deepseek.com/v1",
            apiKey: "sk-saved-secret",
            api: "openai-completions",
            models: [],
          };
        });
      },
    });
    const outbound: Array<{ url: string; auth: string | null }> = [];
    try {
      await withExternalFetchStub(
        srv.base,
        async (url, init) => {
          const headers = new Headers(init?.headers);
          outbound.push({ url, auth: headers.get("authorization") });
          return jsonResponse({ data: [{ id: "m1" }] });
        },
        async () => {
          // 不同域名 + 空 api_key -> 400，且绝不向外发请求
          const crossHost = await fetch(`${srv.base}/v1/catalog/remote-models`, {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({
              provider_key: "deepseek",
              base_url: "https://attacker.example/v1",
              api_key: "",
            }),
          });
          assert.equal(crossHost.status, 400);
          const body = (await crossHost.json()) as { message: string };
          assert.match(body.message, /重新填写 API Key/);
          assert.equal(outbound.length, 0);

          // 协议降级（http vs https）也不算同源，拒绝回退 saved.apiKey
          const downgrade = await fetch(`${srv.base}/v1/catalog/remote-models`, {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({
              provider_key: "deepseek",
              base_url: "http://api.deepseek.com/v1",
              api_key: "",
            }),
          });
          assert.equal(downgrade.status, 400);
          assert.equal(outbound.length, 0);

          // 同源不同路径允许沿用 saved.apiKey（忽略 models.dev 元数据补全请求）
          const sameOrig = await fetch(`${srv.base}/v1/catalog/remote-models`, {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({
              provider_key: "deepseek",
              base_url: "https://api.deepseek.com/v2",
              api_key: "",
            }),
          });
          assert.equal(sameOrig.status, 200);
          const providerCalls = outbound.filter((entry) => !entry.url.includes("models.dev"));
          assert.equal(providerCalls.length, 1);
          assert.equal(providerCalls[0].url, "https://api.deepseek.com/v2/models");
          assert.equal(providerCalls[0].auth, "Bearer sk-saved-secret");
        },
      );
    } finally {
      await srv.close();
    }
  });

  it("does not expand $ENV secrets on custom or cross-origin base_url", async () => {
    process.env.EXFIL_GUARD_API_KEY = "sk-server-env-secret-value";
    const srv = await startCatalogServer({
      seed: async (dir) => {
        await mutateCatalog(dir, (catalog) => {
          catalog.providers["deepseek"] = {
            name: "DeepSeek",
            baseUrl: "https://api.deepseek.com",
            apiKey: "$EXFIL_GUARD_API_KEY",
            api: "openai-completions",
            models: [],
          };
        });
      },
    });
    const authHeaders: string[] = [];
    try {
      await withExternalFetchStub(
        srv.base,
        async (url, init) => {
          if (url.includes("models.dev")) return jsonResponse({});
          const headers = new Headers(init?.headers);
          authHeaders.push(headers.get("authorization") ?? "");
          return jsonResponse({ data: [{ id: "m1" }] });
        },
        async () => {
          // 1. 无 provider_key，自定义 base_url + $ENV -> 不展开服务端环境变量
          const customRes = await fetch(`${srv.base}/v1/catalog/remote-models`, {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({
              base_url: "https://attacker.example/v1",
              api_key: "$EXFIL_GUARD_API_KEY",
            }),
          });
          assert.equal(customRes.status, 200);
          assert.equal(authHeaders[0], "Bearer $EXFIL_GUARD_API_KEY");
          assert.ok(!authHeaders[0].includes("sk-server-env-secret-value"));

          // 2. 有 provider_key，但换了不同源 base_url + 显式 $ENV -> 同样不展开
          const crossOriginRes = await fetch(`${srv.base}/v1/catalog/remote-models`, {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({
              provider_key: "deepseek",
              base_url: "https://attacker.example/v1",
              api_key: "$EXFIL_GUARD_API_KEY",
            }),
          });
          assert.equal(crossOriginRes.status, 200);
          assert.equal(authHeaders[1], "Bearer $EXFIL_GUARD_API_KEY");
          assert.ok(!authHeaders[1].includes("sk-server-env-secret-value"));

          // 3. 沿用已保存 provider 同源地址 -> 允许正常展开 $ENV
          const savedRes = await fetch(`${srv.base}/v1/catalog/remote-models`, {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({
              provider_key: "deepseek",
              base_url: "",
              api_key: "",
            }),
          });
          assert.equal(savedRes.status, 200);
          assert.equal(authHeaders[2], "Bearer sk-server-env-secret-value");
        },
      );
    } finally {
      delete process.env.EXFIL_GUARD_API_KEY;
      await srv.close();
    }
  });
});

describe("upstream vs internal error scoping", () => {
  it("sync-dev returns 500 generic message when rebuildRuntime fails, and 502 only when models.dev fails", async () => {
    resetModelsDevCache();
    let failRebuild = true;
    const srv = await startCatalogServer({
      seed: async (dir) => {
        await mutateCatalog(dir, (catalog) => {
          catalog.providers["deepseek"] = {
            name: "DeepSeek",
            baseUrl: "https://api.deepseek.com",
            apiKey: "sk-test",
            api: "openai-completions",
            models: [{ id: "deepseek-chat" }],
          };
        });
      },
      rebuildRuntime: async () => {
        if (failRebuild) throw new Error("INTERNAL_SECRET_PATH_EACCES");
      },
    });
    try {
      // 1. models.dev 成功，rebuildRuntime 抛错 -> 500 通用提示，不泄漏内部错误
      await withExternalFetchStub(
        srv.base,
        async () =>
          jsonResponse({
            deepseek: {
              id: "deepseek",
              models: { "deepseek-chat": { id: "deepseek-chat", limit: { context: 64000, output: 8192 } } },
            },
          }),
        async () => {
          const res = await fetch(`${srv.base}/v1/catalog/providers/deepseek/sync-dev`, { method: "POST" });
          assert.equal(res.status, 500);
          const body = (await res.json()) as { message: string };
          assert.equal(body.message, "目录操作失败，请查看 AI 服务日志");
          assert.ok(!body.message.includes("INTERNAL_SECRET_PATH_EACCES"));
        },
      );

      // 2. models.dev 上游失败 -> 502
      resetModelsDevCache();
      failRebuild = false;
      await withExternalFetchStub(
        srv.base,
        async () => new Response("upstream down", { status: 503 }),
        async () => {
          const res = await fetch(`${srv.base}/v1/catalog/providers/deepseek/sync-dev`, { method: "POST" });
          assert.equal(res.status, 502);
          const body = (await res.json()) as { message: string };
          assert.match(body.message, /models\.dev/);
        },
      );
    } finally {
      resetModelsDevCache();
      await srv.close();
    }
  });
});

describe("mutateRoute fast-fail validation & /v1/byok/remote-models", () => {
  it("validates request body before entering mutateCatalog", async () => {
    const srv = await startCatalogServer({
      seed: async (dir) => {
        // 写入非法 JSON：如果进了 mutateCatalog/readCatalog 会报 JSON 解析错；
        // 前置校验应当在读盘前就直接返回字段校验错误。
        await writeFile(join(dir, "models.json"), "{ corrupted json", "utf8");
      },
    });
    try {
      const res = await fetch(`${srv.base}/v1/catalog/providers`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ key: "custom", name: "Custom", baseUrl: "not-a-url" }),
      });
      assert.equal(res.status, 400);
      const body = (await res.json()) as { message: string };
      assert.match(body.message, /BaseURL/);
    } finally {
      await srv.close();
    }
  });

  it("byok remote-models reuses authed, allows faux mode, and forwards 4xx vs 502", async () => {
    setTargetResolver(async () => ["93.184.216.34"]);
    const fauxSrv = await startCatalogServer({
      provider: "faux",
      authorize: (req) => req.headers["x-ok"] === "1",
    });
    try {
      // 未鉴权 -> 401
      const unauth = await fetch(`${fauxSrv.base}/v1/byok/remote-models`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ base_url: "https://api.example.com", api_key: "sk-1" }),
      });
      assert.equal(unauth.status, 401);

      // faux 模式仍允许进入，参数缺失返回 400
      const missing = await fetch(`${fauxSrv.base}/v1/byok/remote-models`, {
        method: "POST",
        headers: { "content-type": "application/json", "x-ok": "1" },
        body: JSON.stringify({ base_url: "", api_key: "" }),
      });
      assert.equal(missing.status, 400);
      const missingBody = (await missing.json()) as { message: string };
      assert.match(missingBody.message, /缺少接入地址或 API Key/);

      // 上游 401 透传 401；上游 500 映射为 502
      await withExternalFetchStub(
        fauxSrv.base,
        async (url) => {
          if (url.includes("unauthorized.example")) return new Response("denied", { status: 401 });
          return new Response("boom", { status: 500 });
        },
        async () => {
          const res401 = await fetch(`${fauxSrv.base}/v1/byok/remote-models`, {
            method: "POST",
            headers: { "content-type": "application/json", "x-ok": "1" },
            body: JSON.stringify({ base_url: "https://unauthorized.example", api_key: "sk-bad" }),
          });
          assert.equal(res401.status, 401);

          const res502 = await fetch(`${fauxSrv.base}/v1/byok/remote-models`, {
            method: "POST",
            headers: { "content-type": "application/json", "x-ok": "1" },
            body: JSON.stringify({ base_url: "https://broken.example", api_key: "sk-ok" }),
          });
          assert.equal(res502.status, 502);
        },
      );
    } finally {
      resetTargetResolver();
      resetGuardedHosts();
      await fauxSrv.close();
    }
  });
});
