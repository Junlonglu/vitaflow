/**
 * Model catalog & BYOK remote-models HTTP routes extracted from server.ts.
 *
 * All routes here sit behind the `/v1` auth middleware mounted in server.ts.
 */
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

  function rejectMutations(res: express.Response): boolean {
    if (config.provider !== "faux") return false;
    res.status(400).json({ type: "error", message: "faux 模式下模型目录不可编辑" });
    return true;
  }

  app.get("/v1/catalog", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    try {
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.get("/v1/catalog/env-keys", (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    res.json({ env_keys: listApiKeyEnvNames() });
  });

  app.post("/v1/catalog/providers", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const key = validateProviderKey(req.body?.key);
      const { name, baseUrl, apiKey, accessKeyId, secretAccessKey } = validateProviderBody(req.body ?? {});
      const delta = parseModelDelta(req.body ?? {});
      await mutateCatalog(agentDir, (catalog) => {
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
      });
      await rebuildRuntime();
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.put("/v1/catalog/providers/:key", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const key = validateProviderKey(req.params.key);
      const { name, baseUrl, apiKey, accessKeyId, secretAccessKey } = validateProviderBody(req.body ?? {});
      const delta = parseModelDelta(req.body ?? {});
      await mutateCatalog(agentDir, (catalog) => {
        const provider = requireEditableProvider(catalog, key);
        if (delta.removed.length) {
          assertRefsNotInRoutingGroups(
            catalog,
            delta.removed.map((modelId) => `${key}/${modelId}`),
          );
        }
        provider.name = name;
        provider.baseUrl = baseUrl;
        if (apiKey) provider.apiKey = apiKey;
        if (accessKeyId) provider.access_key_id = accessKeyId;
        if (secretAccessKey) provider.secret_access_key = secretAccessKey;
        applyModelDelta(provider, delta);
      });
      await rebuildRuntime();
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.delete("/v1/catalog/providers/:key", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const key = validateProviderKey(req.params.key);
      const cascade = req.query.cascade === "1" || req.query.cascade === "true";
      await mutateCatalog(agentDir, (catalog) => {
        const provider = requireEditableProvider(catalog, key);
        const models = provider.models || [];
        if (!cascade && models.length) throw new CatalogError("请先删除该服务商下的全部模型");
        if (models.length) {
          assertRefsNotInRoutingGroups(
            catalog,
            models.map((model) => `${key}/${model.id}`),
          );
        }
        delete catalog.providers[key];
      });
      await rebuildRuntime();
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.post("/v1/catalog/providers/:key/models", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const key = validateProviderKey(req.params.key);
      const id = validateModelId(req.body?.id);
      const body = validateModelBody(req.body ?? {});
      await mutateCatalog(agentDir, (catalog) => {
        const provider = requireEditableProvider(catalog, key);
        provider.models = provider.models || [];
        if (provider.models.some((model) => model.id === id)) throw new CatalogError(`模型 ${id} 已存在`);
        provider.models.push({ id, ...body });
      });
      await rebuildRuntime();
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.put("/v1/catalog/providers/:key/models/:modelId", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const key = validateProviderKey(req.params.key);
      const id = validateModelId(req.params.modelId);
      const body = validateModelBody(req.body ?? {});
      await mutateCatalog(agentDir, (catalog) => {
        const provider = requireEditableProvider(catalog, key);
        const model = (provider.models || []).find((entry) => entry.id === id);
        if (!model) throw new CatalogError(`模型 ${key}/${id} 不存在`);
        Object.assign(model, body);
      });
      await rebuildRuntime();
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.delete("/v1/catalog/providers/:key/models/:modelId", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const key = validateProviderKey(req.params.key);
      const id = validateModelId(req.params.modelId);
      await mutateCatalog(agentDir, (catalog) => {
        const provider = requireEditableProvider(catalog, key);
        const models = provider.models || [];
        const next = models.filter((model) => model.id !== id);
        if (next.length === models.length) throw new CatalogError(`模型 ${key}/${id} 不存在`);
        assertRefsNotInRoutingGroups(catalog, [`${key}/${id}`]);
        provider.models = next;
      });
      await rebuildRuntime();
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.post("/v1/catalog/providers/:key/sync-dev", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const key = validateProviderKey(req.params.key);
      const dev = await fetchModelsDev();
      let summary: ReturnType<typeof enrichProviderFromModelsDev> | null = null;
      await mutateCatalog(agentDir, (catalog) => {
        const provider = requireEditableProvider(catalog, key);
        summary = enrichProviderFromModelsDev(key, provider, dev, new Date());
      });
      await rebuildRuntime();
      await catalogResponse(res, summary);
    } catch (err) {
      if (err instanceof CatalogError) return handleCatalogError(res, err);
      console.error("[vitaflow-ai] models.dev sync failed:", err);
      res.status(502).json({ type: "error", message: (err as Error).message || "同步模型资料失败" });
    }
  });

  app.get("/v1/catalog/providers/:key/remote-models", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (config.provider === "faux") return void res.status(400).json({ type: "error", message: "faux 模式下不可操作真实服务商" });
    try {
      const key = validateProviderKey(req.params.key);
      const catalog = await readCatalog(agentDir);
      const provider = requireEditableProvider(catalog, key);
      const models = await withModelMetadata(key, provider, await fetchRemoteModels(provider));
      res.json({ models });
    } catch (err) {
      if (err instanceof CatalogError) return handleCatalogError(res, err);
      console.error("[vitaflow-ai] remote model list failed:", err);
      res.status(502).json({ type: "error", message: (err as Error).message || "获取模型列表失败" });
    }
  });

  app.post("/v1/catalog/remote-models", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (config.provider === "faux") return void res.status(400).json({ type: "error", message: "faux 模式下不可操作真实服务商" });
    try {
      const baseUrl = String(req.body?.base_url ?? "").trim();
      const apiKey = String(req.body?.api_key ?? "").trim();
      const providerKey = String(req.body?.provider_key ?? "").trim();
      let saved: CatalogProvider | null = null;
      if (providerKey) {
        const catalog = await readCatalog(agentDir);
        saved = requireEditableProvider(catalog, validateProviderKey(providerKey));
      }
      const provider: CatalogProvider = {
        name: saved?.name,
        baseUrl: baseUrl || saved?.baseUrl || "",
        apiKey: apiKey || saved?.apiKey,
        api: saved?.api || "openai-completions",
        models: [],
      };
      const models = await withModelMetadata(providerKey, provider, await fetchRemoteModels(provider));
      res.json({ models });
    } catch (err) {
      if (err instanceof CatalogError) return handleCatalogError(res, err);
      console.error("[vitaflow-ai] remote model list (typed) failed:", err);
      res.status(502).json({ type: "error", message: (err as Error).message || "获取模型列表失败" });
    }
  });

  app.post("/v1/byok/remote-models", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    try {
      const baseUrl = String(req.body?.base_url ?? "").trim();
      const apiKey = String(req.body?.api_key ?? "").trim();
      if (!baseUrl || !apiKey) {
        return void res.status(400).json({ type: "error", message: "缺少接入地址或 API Key" });
      }
      const provider: CatalogProvider = {
        baseUrl,
        apiKey,
        api: "openai-completions",
        models: [],
      };
      const remote = await fetchRemoteModels(provider, {
        allowEnv: false,
        requirePublicTarget: true,
        redactErrorBody: true,
      });
      const models = await withModelMetadata("", provider, remote);
      res.json({ models });
    } catch (err) {
      console.error("[vitaflow-ai] byok remote model list failed:", err);
      const status = (err as { status?: number })?.status;
      res.status(status && status >= 400 && status < 500 ? status : 502).json({
        type: "error",
        message: (err as Error).message || "获取模型列表失败",
      });
    }
  });

  app.post("/v1/catalog/providers/:key/import-models", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const key = validateProviderKey(req.params.key);
      const ids: unknown[] = Array.isArray(req.body?.ids) ? req.body.ids : [];
      const cleaned: string[] = [...new Set(ids.map((id: unknown) => validateModelId(id)))];
      if (!cleaned.length) throw new CatalogError("请至少选择一个要导入的模型");
      let added = 0;
      await mutateCatalog(agentDir, (catalog) => {
        const provider = requireEditableProvider(catalog, key);
        provider.models = provider.models || [];
        const existing = new Set(provider.models.map((model) => model.id));
        for (const id of cleaned) {
          if (existing.has(id)) continue;
          provider.models.push({ id });
          added += 1;
        }
      });
      await rebuildRuntime();
      await catalogResponse(res, { added });
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.post("/v1/catalog/providers/:key/probe", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (config.provider === "faux") return void res.status(400).json({ type: "error", message: "faux 模式下不可测试真实模型" });
    try {
      const key = validateProviderKey(req.params.key);
      const id = validateModelId(req.body?.model_id);
      const catalog = await readCatalog(agentDir);
      const provider = requireEditableProvider(catalog, key);
      if (!(provider.models || []).some((model) => model.id === id)) {
        throw new CatalogError(`模型 ${key}/${id} 不存在`);
      }
      const result = await probeCatalogModel(provider, id);
      res.json(result);
    } catch (err) {
      if (err instanceof CatalogError) return handleCatalogError(res, err);
      console.error("[vitaflow-ai] model probe failed:", err);
      res.status(502).json({ type: "error", message: (err as Error).message || "测试模型失败" });
    }
  });

  app.get("/v1/catalog/providers/:key/balance", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (config.provider === "faux") return void res.status(400).json({ type: "error", message: "faux 模式下无真实余额" });
    try {
      const key = validateProviderKey(req.params.key);
      const catalog = await readCatalog(agentDir);
      const provider = requireEditableProvider(catalog, key);
      const snapshot = await queryProviderBalance(key, provider);
      res.json(snapshot);
    } catch (err) {
      if (err instanceof CatalogError) return handleCatalogError(res, err);
      console.error("[vitaflow-ai] balance query failed:", err);
      res.status(502).json({ type: "error", message: (err as Error).message || "余额查询失败" });
    }
  });

  app.get("/v1/catalog/providers/:key/plan-usage", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (config.provider === "faux") return void res.status(400).json({ type: "error", message: "faux 模式下无套餐用量" });
    try {
      const key = validateProviderKey(req.params.key);
      const catalog = await readCatalog(agentDir);
      const provider = requireEditableProvider(catalog, key);
      const result = await queryPlanUsage(key, provider);
      res.json(result);
    } catch (err) {
      if (err instanceof CatalogError) return handleCatalogError(res, err);
      console.error("[vitaflow-ai] plan usage query failed:", err);
      res.status(502).json({ type: "error", message: (err as Error).message || "套餐用量查询失败" });
    }
  });

  app.post("/v1/catalog/groups", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const body = validateRoutingGroupBody(req.body ?? {});
      await mutateCatalog(agentDir, (catalog) => {
        catalog.routing_groups = catalog.routing_groups ?? [];
        if (catalog.routing_groups.some((group) => group.id === body.id)) {
          throw new CatalogError(`路由组 ${body.id} 已存在`);
        }
        assertGroupMembersExist(catalog, body.members);
        catalog.routing_groups.push({ id: body.id, strategy: body.strategy, members: body.members });
      });
      await rebuildRuntime();
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.put("/v1/catalog/groups/:id", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const id = validateGroupId(req.params.id);
      const body = validateRoutingGroupBody({ ...req.body, id });
      await mutateCatalog(agentDir, (catalog) => {
        const group = (catalog.routing_groups ?? []).find((entry) => entry.id === id);
        if (!group) throw new CatalogError(`路由组 ${id} 不存在`);
        assertGroupMembersExist(catalog, body.members);
        group.strategy = body.strategy;
        group.members = body.members;
      });
      await rebuildRuntime();
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });

  app.delete("/v1/catalog/groups/:id", async (req, res) => {
    if (!authorize(req)) return void res.status(401).json({ type: "error", message: "未授权：需要有效的服务令牌" });
    if (rejectMutations(res)) return;
    try {
      const id = validateGroupId(req.params.id);
      await mutateCatalog(agentDir, (catalog) => {
        const groups = catalog.routing_groups ?? [];
        const next = groups.filter((group) => group.id !== id);
        if (next.length === groups.length) throw new CatalogError(`路由组 ${id} 不存在`);
        catalog.routing_groups = next;
      });
      await rebuildRuntime();
      await catalogResponse(res);
    } catch (err) {
      handleCatalogError(res, err);
    }
  });
}
