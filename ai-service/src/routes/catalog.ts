import type express from "express";
import { queryProviderBalance } from "../balance.js";
import {
  CatalogError,
  applyModelDelta,
  assertGroupMembersExist,
  type CatalogFile,
  type CatalogProvider,
  fauxCatalog,
  listApiKeyEnvNames,
  mutateCatalog,
  parseModelDelta,
  readCatalog,
  renderProviders,
  requireEditableProvider,
  validateGroupId,
  validateModelBody,
  validateModelId,
  validateProviderBody,
  validateProviderKey,
  validateRoutingGroupBody,
} from "../catalog.js";
import type { ServiceConfig } from "../config.js";
import { enrichProviderFromModelsDev, fetchModelsDev, guessModelsDevKey } from "../modelsdev.js";
import { queryPlanUsage } from "../planusage.js";
import { fetchRemoteModels, probeCatalogModel, type RemoteModel } from "../probe.js";

export class CatalogConflictError extends CatalogError {}

class UpstreamError extends Error {
  constructor(
    message: string,
    readonly status = 502,
    cause?: unknown,
  ) {
    super(message, cause !== undefined ? { cause } : undefined);
  }
}

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : "";
}

function sameOrigin(a: string, b: string): boolean {
  try {
    const ua = new URL(a);
    const ub = new URL(b);
    return (ua.protocol === "http:" || ua.protocol === "https:") && ua.origin === ub.origin;
  } catch {
    return false;
  }
}

async function runUpstream<T>(
  fn: () => Promise<T>,
  logLabel: string,
  fallback: string,
  options?: { forward4xx?: boolean },
): Promise<T> {
  try {
    return await fn();
  } catch (err) {
    if (err instanceof CatalogError) throw err;
    console.error(`[vitaflow-ai] ${logLabel}:`, err);
    const rawStatus =
      options?.forward4xx && err && typeof err === "object" && "status" in err
        ? (err as { status?: unknown }).status
        : undefined;
    const status = typeof rawStatus === "number" && rawStatus >= 400 && rawStatus < 500 ? rawStatus : 502;
    throw new UpstreamError(errorMessage(err) || fallback, status, err);
  }
}

export function assertRefsNotInRoutingGroups(catalog: CatalogFile, removedRefs: Iterable<string>): void {
  const removed = new Set(Array.from(removedRefs, (ref) => ref.trim()).filter(Boolean));
  if (!removed.size) return;
  for (const group of catalog.routing_groups ?? []) {
    for (const member of group.members ?? []) {
      if (removed.has(member)) {
        throw new CatalogConflictError(`模型 ${member} 仍在路由组 group/${group.id} 中，请先从路由组移除`);
      }
    }
  }
}

export interface CatalogRouteDeps {
  config: ServiceConfig;
  agentDir: string;
  authorize: (req: express.Request) => boolean;
  rebuildRuntime: () => Promise<void>;
}

async function withModelMetadata(
  providerKey: string,
  provider: CatalogProvider,
  models: RemoteModel[],
): Promise<RemoteModel[]> {
  if (!models.length) return models;
  try {
    const dev = await fetchModelsDev();
    const matchKey = providerKey || guessModelsDevKey(provider.baseUrl || "") || "";
    const temp = {
      ...provider,
      models: models.map((model) => ({ id: model.id })) as CatalogProvider["models"],
    };
    enrichProviderFromModelsDev(matchKey, temp, dev, new Date());
    return temp.models.map((model, index) => ({
      id: model.id,
      name: models[index]?.name ?? null,
      context_window: model.contextWindow ?? null,
      max_tokens: model.maxTokens ?? null,
      input: model.input ?? null,
    }));
  } catch (err) {
    console.warn("[vitaflow-ai] models.dev enrichment skipped:", errorMessage(err));
    return models;
  }
}

export function registerCatalogRoutes(app: express.Express, deps: CatalogRouteDeps): void {
  const { config, agentDir, authorize, rebuildRuntime } = deps;

  function catalogViews(): Record<string, unknown> {
    return { provider_mode: config.provider, providers: config.provider === "faux" ? fauxCatalog() : [] };
  }

  async function catalogResponse(res: express.Response, extra?: unknown): Promise<void> {
    if (config.provider === "faux") {
      res.json({ ...catalogViews(), providers: fauxCatalog() });
      return;
    }
    const catalog = await readCatalog(agentDir);
    const payload: Record<string, unknown> = {
      ...catalogViews(),
      providers: renderProviders(catalog),
      routing_groups: catalog.routing_groups ?? [],
    };
    if (extra !== undefined) payload.extra = extra;
    res.json(payload);
  }

  function handleCatalogError(res: express.Response, err: unknown): void {
    if (err instanceof CatalogConflictError) {
      res.status(409).json({ type: "error", message: err.message });
      return;
    }
    if (err instanceof CatalogError) {
      res.status(400).json({ type: "error", message: err.message });
      return;
    }
    if (err instanceof UpstreamError) {
      res.status(err.status).json({ type: "error", message: err.message });
      return;
    }
    console.error("[vitaflow-ai] catalog error:", err);
    res.status(500).json({ type: "error", message: "目录操作失败，请查看 AI 服务日志" });
  }

  function authed(
    handler: (req: express.Request, res: express.Response) => Promise<void> | void,
    options?: {
      fauxError?: string;
    },
  ): express.RequestHandler {
    return async (req, res) => {
      if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
      if (options?.fauxError && config.provider === "faux") {
        return void res.status(400).json({ type: "error", message: options.fauxError });
      }
      try {
        await handler(req, res);
      } catch (err) {
        handleCatalogError(res, err);
      }
    };
  }

  function mutateRoute<TInput>(
    parse: (req: express.Request) => TInput,
    apply: (input: TInput, catalog: CatalogFile) => unknown,
  ): express.RequestHandler {
    return authed(
      async (req, res) => {
        const input = parse(req);
        let extra: unknown = undefined;
        await mutateCatalog(agentDir, (catalog) => {
          extra = apply(input, catalog);
        });
        await rebuildRuntime();
        await catalogResponse(res, extra);
      },
      { fauxError: "faux 模式下模型目录不可编辑" },
    );
  }

  async function loadProvider(rawKey: unknown): Promise<{ key: string; provider: CatalogProvider }> {
    const key = validateProviderKey(rawKey);
    const catalog = await readCatalog(agentDir);
    return { key, provider: requireEditableProvider(catalog, key) };
  }

  app.get("/v1/catalog", authed((_req, res) => catalogResponse(res)));

  app.get("/v1/catalog/env-keys", authed((_req, res) => {
    res.json({ env_keys: listApiKeyEnvNames() });
  }));

  app.post("/v1/catalog/providers", mutateRoute(
    (req) => ({
      key: validateProviderKey(req.body?.key),
      body: validateProviderBody(req.body ?? {}),
      delta: parseModelDelta(req.body ?? {}),
    }),
    ({ key, body: { name, baseUrl, apiKey, accessKeyId, secretAccessKey }, delta }, catalog) => {
      if (Object.hasOwn(catalog.providers, key)) throw new CatalogError(`服务商 ${key} 已存在`);
      catalog.providers[key] = {
        name,
        baseUrl,
        apiKey: apiKey || undefined,
        ...(accessKeyId || secretAccessKey ? { access_key_id: accessKeyId || undefined, secret_access_key: secretAccessKey || undefined } : {}),
        api: "openai-completions",
        models: [],
      };
      applyModelDelta(catalog.providers[key], delta);
    },
  ));

  app.put("/v1/catalog/providers/:key", mutateRoute(
    (req) => ({
      key: validateProviderKey(req.params.key),
      body: validateProviderBody(req.body ?? {}),
      delta: parseModelDelta(req.body ?? {}),
    }),
    ({ key, body: { name, baseUrl, apiKey, accessKeyId, secretAccessKey }, delta }, catalog) => {
      const provider = requireEditableProvider(catalog, key);
      if (delta.removed.length) {
        assertRefsNotInRoutingGroups(catalog, delta.removed.map((modelId) => `${key}/${modelId}`));
      }
      provider.name = name;
      provider.baseUrl = baseUrl;
      if (apiKey) provider.apiKey = apiKey;
      if (accessKeyId) provider.access_key_id = accessKeyId;
      if (secretAccessKey) provider.secret_access_key = secretAccessKey;
      applyModelDelta(provider, delta);
    },
  ));

  app.delete("/v1/catalog/providers/:key", mutateRoute(
    (req) => ({
      key: validateProviderKey(req.params.key),
      cascade: req.query.cascade === "1" || req.query.cascade === "true",
    }),
    ({ key, cascade }, catalog) => {
      const provider = requireEditableProvider(catalog, key);
      const models = provider.models || [];
      if (!cascade && models.length) throw new CatalogError("请先删除该服务商下的全部模型");
      if (models.length) {
        assertRefsNotInRoutingGroups(catalog, models.map((model) => `${key}/${model.id}`));
      }
      delete catalog.providers[key];
    },
  ));

  app.post("/v1/catalog/providers/:key/models", mutateRoute(
    (req) => ({
      key: validateProviderKey(req.params.key),
      id: validateModelId(req.body?.id),
      body: validateModelBody(req.body ?? {}),
    }),
    ({ key, id, body }, catalog) => {
      const provider = requireEditableProvider(catalog, key);
      provider.models = provider.models || [];
      if (provider.models.some((model) => model.id === id)) throw new CatalogError(`模型 ${id} 已存在`);
      provider.models.push({ id, ...body });
    },
  ));

  app.put("/v1/catalog/providers/:key/models/:modelId", mutateRoute(
    (req) => ({
      key: validateProviderKey(req.params.key),
      id: validateModelId(req.params.modelId),
      body: validateModelBody(req.body ?? {}),
    }),
    ({ key, id, body }, catalog) => {
      const provider = requireEditableProvider(catalog, key);
      const model = (provider.models || []).find((entry) => entry.id === id);
      if (!model) throw new CatalogError(`模型 ${key}/${id} 不存在`);
      Object.assign(model, body);
    },
  ));

  app.delete("/v1/catalog/providers/:key/models/:modelId", mutateRoute(
    (req) => ({
      key: validateProviderKey(req.params.key),
      id: validateModelId(req.params.modelId),
    }),
    ({ key, id }, catalog) => {
      const provider = requireEditableProvider(catalog, key);
      const models = provider.models || [];
      const next = models.filter((model) => model.id !== id);
      if (next.length === models.length) throw new CatalogError(`模型 ${key}/${id} 不存在`);
      assertRefsNotInRoutingGroups(catalog, [`${key}/${id}`]);
      provider.models = next;
    },
  ));

  app.post("/v1/catalog/providers/:key/sync-dev", authed(
    async (req, res) => {
      const key = validateProviderKey(req.params.key);
      const dev = await runUpstream(
        () => fetchModelsDev(),
        "models.dev sync failed",
        "同步模型资料失败",
      );
      let summary: ReturnType<typeof enrichProviderFromModelsDev> | null = null;
      await mutateCatalog(agentDir, (catalog) => {
        summary = enrichProviderFromModelsDev(key, requireEditableProvider(catalog, key), dev, new Date());
      });
      await rebuildRuntime();
      await catalogResponse(res, summary);
    },
    { fauxError: "faux 模式下模型目录不可编辑" },
  ));

  app.get("/v1/catalog/providers/:key/remote-models", authed(
    async (req, res) => {
      const { key, provider } = await loadProvider(req.params.key);
      const remote = await runUpstream(
        () => fetchRemoteModels(provider),
        "remote model list failed",
        "获取模型列表失败",
      );
      res.json({ models: await withModelMetadata(key, provider, remote) });
    },
    { fauxError: "faux 模式下不可操作真实服务商" },
  ));

  app.post("/v1/catalog/remote-models", authed(
    async (req, res) => {
      const baseUrl = String(req.body?.base_url ?? "").trim();
      const apiKey = String(req.body?.api_key ?? "").trim();
      const providerKey = String(req.body?.provider_key ?? "").trim();
      const saved = providerKey ? (await loadProvider(providerKey)).provider : null;
      const isSavedOrigin = Boolean(saved?.baseUrl && (!baseUrl || sameOrigin(baseUrl, saved.baseUrl)));
      if (saved && baseUrl && !isSavedOrigin && !apiKey) {
        throw new CatalogError("更改接入地址时请重新填写 API Key");
      }
      const provider: CatalogProvider = {
        name: saved?.name,
        baseUrl: baseUrl || saved?.baseUrl || "",
        apiKey: apiKey || (isSavedOrigin ? saved?.apiKey : undefined),
        api: saved?.api || "openai-completions",
        models: [],
      };
      const remote = await runUpstream(
        () => fetchRemoteModels(provider, { allowEnv: isSavedOrigin }),
        "remote model list (typed) failed",
        "获取模型列表失败",
      );
      res.json({ models: await withModelMetadata(providerKey, provider, remote) });
    },
    { fauxError: "faux 模式下不可操作真实服务商" },
  ));

  app.post("/v1/byok/remote-models", authed(async (req, res) => {
    const baseUrl = String(req.body?.base_url ?? "").trim();
    const apiKey = String(req.body?.api_key ?? "").trim();
    if (!baseUrl || !apiKey) {
      throw new CatalogError("缺少接入地址或 API Key");
    }
    const provider: CatalogProvider = { baseUrl, apiKey, api: "openai-completions", models: [] };
    const remote = await runUpstream(
      () => fetchRemoteModels(provider, {
        allowEnv: false,
        requirePublicTarget: true,
        redactErrorBody: true,
      }),
      "byok remote model list failed",
      "获取模型列表失败",
      { forward4xx: true },
    );
    res.json({ models: await withModelMetadata("", provider, remote) });
  }));

  app.post("/v1/catalog/providers/:key/import-models", mutateRoute(
    (req) => {
      const key = validateProviderKey(req.params.key);
      const ids: unknown[] = Array.isArray(req.body?.ids) ? req.body.ids : [];
      const cleaned = [...new Set(ids.map((id) => validateModelId(id)))];
      if (!cleaned.length) throw new CatalogError("请至少选择一个要导入的模型");
      return { key, cleaned };
    },
    ({ key, cleaned }, catalog) => {
      const provider = requireEditableProvider(catalog, key);
      provider.models = provider.models || [];
      const existing = new Set(provider.models.map((model) => model.id));
      let added = 0;
      for (const id of cleaned) {
        if (existing.has(id)) continue;
        provider.models.push({ id });
        added += 1;
      }
      return { added };
    },
  ));

  app.post("/v1/catalog/providers/:key/probe", authed(
    async (req, res) => {
      const key = validateProviderKey(req.params.key);
      const id = validateModelId(req.body?.model_id);
      const { provider } = await loadProvider(key);
      if (!(provider.models || []).some((model) => model.id === id)) {
        throw new CatalogError(`模型 ${key}/${id} 不存在`);
      }
      res.json(await runUpstream(
        () => probeCatalogModel(provider, id),
        "model probe failed",
        "测试模型失败",
      ));
    },
    { fauxError: "faux 模式下不可测试真实模型" },
  ));

  app.get("/v1/catalog/providers/:key/balance", authed(
    async (req, res) => {
      const { key, provider } = await loadProvider(req.params.key);
      res.json(await runUpstream(
        () => queryProviderBalance(key, provider),
        "balance query failed",
        "余额查询失败",
      ));
    },
    { fauxError: "faux 模式下无真实余额" },
  ));

  app.get("/v1/catalog/providers/:key/plan-usage", authed(
    async (req, res) => {
      const { key, provider } = await loadProvider(req.params.key);
      res.json(await runUpstream(
        () => queryPlanUsage(key, provider),
        "plan usage query failed",
        "套餐用量查询失败",
      ));
    },
    { fauxError: "faux 模式下无套餐用量" },
  ));

  app.post("/v1/catalog/groups", mutateRoute(
    (req) => validateRoutingGroupBody(req.body ?? {}),
    (body, catalog) => {
      catalog.routing_groups = catalog.routing_groups ?? [];
      if (catalog.routing_groups.some((group) => group.id === body.id)) {
        throw new CatalogError(`路由组 ${body.id} 已存在`);
      }
      assertGroupMembersExist(catalog, body.members);
      catalog.routing_groups.push({ id: body.id, strategy: body.strategy, members: body.members });
    },
  ));

  app.put("/v1/catalog/groups/:id", mutateRoute(
    (req) => {
      const id = validateGroupId(req.params.id);
      return validateRoutingGroupBody({ ...req.body, id });
    },
    (body, catalog) => {
      const group = (catalog.routing_groups ?? []).find((entry) => entry.id === body.id);
      if (!group) throw new CatalogError(`路由组 ${body.id} 不存在`);
      assertGroupMembersExist(catalog, body.members);
      group.strategy = body.strategy;
      group.members = body.members;
    },
  ));

  app.delete("/v1/catalog/groups/:id", mutateRoute(
    (req) => validateGroupId(req.params.id),
    (id, catalog) => {
      const groups = catalog.routing_groups ?? [];
      const next = groups.filter((group) => group.id !== id);
      if (next.length === groups.length) throw new CatalogError(`路由组 ${id} 不存在`);
      catalog.routing_groups = next;
    },
  ));
}
