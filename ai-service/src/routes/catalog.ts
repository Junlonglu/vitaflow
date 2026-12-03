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
    console.warn("[vitaflow-ai] models.dev enrichment skipped:", (err as Error).message);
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
    console.error("[vitaflow-ai] catalog error:", err);
    res.status(500).json({ type: "error", message: "目录操作失败，请查看 AI 服务日志" });
  }

  function authed(
    handler: (req: express.Request, res: express.Response) => Promise<void> | void,
    options?: {
      fauxError?: string;
      upstreamError?: { log: string; fallback: string };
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
        if (options?.upstreamError && !(err instanceof CatalogError)) {
          console.error(`[vitaflow-ai] ${options.upstreamError.log}:`, err);
          res.status(502).json({ type: "error", message: (err as Error).message || options.upstreamError.fallback });
          return;
        }
        handleCatalogError(res, err);
      }
    };
  }

  function mutateRoute(
    fn: (req: express.Request, catalog: CatalogFile) => unknown,
    options?: { upstreamError?: { log: string; fallback: string } },
  ): express.RequestHandler {
    return authed(
      async (req, res) => {
        let extra: unknown = undefined;
        await mutateCatalog(agentDir, (catalog) => {
          extra = fn(req, catalog);
        });
        await rebuildRuntime();
        await catalogResponse(res, extra);
      },
      { fauxError: "faux 模式下模型目录不可编辑", upstreamError: options?.upstreamError },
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

  app.post("/v1/catalog/providers", mutateRoute((req, catalog) => {
    const key = validateProviderKey(req.body?.key);
    const { name, baseUrl, apiKey, accessKeyId, secretAccessKey } = validateProviderBody(req.body ?? {});
    const delta = parseModelDelta(req.body ?? {});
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
  }));

  app.put("/v1/catalog/providers/:key", mutateRoute((req, catalog) => {
    const key = validateProviderKey(req.params.key);
    const { name, baseUrl, apiKey, accessKeyId, secretAccessKey } = validateProviderBody(req.body ?? {});
    const delta = parseModelDelta(req.body ?? {});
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
  }));

  app.delete("/v1/catalog/providers/:key", mutateRoute((req, catalog) => {
    const key = validateProviderKey(req.params.key);
    const cascade = req.query.cascade === "1" || req.query.cascade === "true";
    const provider = requireEditableProvider(catalog, key);
    const models = provider.models || [];
    if (!cascade && models.length) throw new CatalogError("请先删除该服务商下的全部模型");
    if (models.length) {
      assertRefsNotInRoutingGroups(catalog, models.map((model) => `${key}/${model.id}`));
    }
    delete catalog.providers[key];
  }));

  app.post("/v1/catalog/providers/:key/models", mutateRoute((req, catalog) => {
    const key = validateProviderKey(req.params.key);
    const id = validateModelId(req.body?.id);
    const body = validateModelBody(req.body ?? {});
    const provider = requireEditableProvider(catalog, key);
    provider.models = provider.models || [];
    if (provider.models.some((model) => model.id === id)) throw new CatalogError(`模型 ${id} 已存在`);
    provider.models.push({ id, ...body });
  }));

  app.put("/v1/catalog/providers/:key/models/:modelId", mutateRoute((req, catalog) => {
    const key = validateProviderKey(req.params.key);
    const id = validateModelId(req.params.modelId);
    const body = validateModelBody(req.body ?? {});
    const provider = requireEditableProvider(catalog, key);
    const model = (provider.models || []).find((entry) => entry.id === id);
    if (!model) throw new CatalogError(`模型 ${key}/${id} 不存在`);
    Object.assign(model, body);
  }));

  app.delete("/v1/catalog/providers/:key/models/:modelId", mutateRoute((req, catalog) => {
    const key = validateProviderKey(req.params.key);
    const id = validateModelId(req.params.modelId);
    const provider = requireEditableProvider(catalog, key);
    const models = provider.models || [];
    const next = models.filter((model) => model.id !== id);
    if (next.length === models.length) throw new CatalogError(`模型 ${key}/${id} 不存在`);
    assertRefsNotInRoutingGroups(catalog, [`${key}/${id}`]);
    provider.models = next;
  }));

  app.post("/v1/catalog/providers/:key/sync-dev", authed(
    async (req, res) => {
      const key = validateProviderKey(req.params.key);
      const dev = await fetchModelsDev();
      let summary: ReturnType<typeof enrichProviderFromModelsDev> | null = null;
      await mutateCatalog(agentDir, (catalog) => {
        summary = enrichProviderFromModelsDev(key, requireEditableProvider(catalog, key), dev, new Date());
      });
      await rebuildRuntime();
      await catalogResponse(res, summary);
    },
    { fauxError: "faux 模式下模型目录不可编辑", upstreamError: { log: "models.dev sync failed", fallback: "同步模型资料失败" } },
  ));

  app.get("/v1/catalog/providers/:key/remote-models", authed(
    async (req, res) => {
      const { key, provider } = await loadProvider(req.params.key);
      res.json({ models: await withModelMetadata(key, provider, await fetchRemoteModels(provider)) });
    },
    { fauxError: "faux 模式下不可操作真实服务商", upstreamError: { log: "remote model list failed", fallback: "获取模型列表失败" } },
  ));

  app.post("/v1/catalog/remote-models", authed(
    async (req, res) => {
      const baseUrl = String(req.body?.base_url ?? "").trim();
      const apiKey = String(req.body?.api_key ?? "").trim();
      const providerKey = String(req.body?.provider_key ?? "").trim();
      const saved = providerKey ? (await loadProvider(providerKey)).provider : null;
      const provider: CatalogProvider = {
        name: saved?.name,
        baseUrl: baseUrl || saved?.baseUrl || "",
        apiKey: apiKey || saved?.apiKey,
        api: saved?.api || "openai-completions",
        models: [],
      };
      res.json({ models: await withModelMetadata(providerKey, provider, await fetchRemoteModels(provider)) });
    },
    { fauxError: "faux 模式下不可操作真实服务商", upstreamError: { log: "remote model list (typed) failed", fallback: "获取模型列表失败" } },
  ));

  app.post("/v1/byok/remote-models", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    try {
      const baseUrl = String(req.body?.base_url ?? "").trim();
      const apiKey = String(req.body?.api_key ?? "").trim();
      if (!baseUrl || !apiKey) {
        return void res.status(400).json({ type: "error", message: "缺少接入地址或 API Key" });
      }
      const provider: CatalogProvider = { baseUrl, apiKey, api: "openai-completions", models: [] };
      const remote = await fetchRemoteModels(provider, {
        allowEnv: false,
        requirePublicTarget: true,
        redactErrorBody: true,
      });
      res.json({ models: await withModelMetadata("", provider, remote) });
    } catch (err) {
      console.error("[vitaflow-ai] byok remote model list failed:", err);
      const status = (err as { status?: number })?.status;
      res.status(status && status >= 400 && status < 500 ? status : 502).json({
        type: "error",
        message: (err as Error).message || "获取模型列表失败",
      });
    }
  });

  app.post("/v1/catalog/providers/:key/import-models", mutateRoute((req, catalog) => {
    const key = validateProviderKey(req.params.key);
    const ids: unknown[] = Array.isArray(req.body?.ids) ? req.body.ids : [];
    const cleaned = [...new Set(ids.map((id) => validateModelId(id)))];
    if (!cleaned.length) throw new CatalogError("请至少选择一个要导入的模型");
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
  }));

  app.post("/v1/catalog/providers/:key/probe", authed(
    async (req, res) => {
      const { key, provider } = await loadProvider(req.params.key);
      const id = validateModelId(req.body?.model_id);
      if (!(provider.models || []).some((model) => model.id === id)) {
        throw new CatalogError(`模型 ${key}/${id} 不存在`);
      }
      res.json(await probeCatalogModel(provider, id));
    },
    { fauxError: "faux 模式下不可测试真实模型", upstreamError: { log: "model probe failed", fallback: "测试模型失败" } },
  ));

  app.get("/v1/catalog/providers/:key/balance", authed(
    async (req, res) => {
      const { key, provider } = await loadProvider(req.params.key);
      res.json(await queryProviderBalance(key, provider));
    },
    { fauxError: "faux 模式下无真实余额", upstreamError: { log: "balance query failed", fallback: "余额查询失败" } },
  ));

  app.get("/v1/catalog/providers/:key/plan-usage", authed(
    async (req, res) => {
      const { key, provider } = await loadProvider(req.params.key);
      res.json(await queryPlanUsage(key, provider));
    },
    { fauxError: "faux 模式下无套餐用量", upstreamError: { log: "plan usage query failed", fallback: "套餐用量查询失败" } },
  ));

  app.post("/v1/catalog/groups", mutateRoute((req, catalog) => {
    const body = validateRoutingGroupBody(req.body ?? {});
    catalog.routing_groups = catalog.routing_groups ?? [];
    if (catalog.routing_groups.some((group) => group.id === body.id)) {
      throw new CatalogError(`路由组 ${body.id} 已存在`);
    }
    assertGroupMembersExist(catalog, body.members);
    catalog.routing_groups.push({ id: body.id, strategy: body.strategy, members: body.members });
  }));

  app.put("/v1/catalog/groups/:id", mutateRoute((req, catalog) => {
    const id = validateGroupId(req.params.id);
    const body = validateRoutingGroupBody({ ...req.body, id });
    const group = (catalog.routing_groups ?? []).find((entry) => entry.id === id);
    if (!group) throw new CatalogError(`路由组 ${id} 不存在`);
    assertGroupMembersExist(catalog, body.members);
    group.strategy = body.strategy;
    group.members = body.members;
  }));

  app.delete("/v1/catalog/groups/:id", mutateRoute((req, catalog) => {
    const id = validateGroupId(req.params.id);
    const groups = catalog.routing_groups ?? [];
    const next = groups.filter((group) => group.id !== id);
    if (next.length === groups.length) throw new CatalogError(`路由组 ${id} 不存在`);
    catalog.routing_groups = next;
  }));
}
