// Express 4 不捕获 async 路由拒绝，Node 22 默认会将其升级为进程退出；所有 async 路由必须经 runHandler 收口。
import type express from "express";
import type { ChatStreamEvent } from "./agent.js";

export function sendEvent(res: express.Response, event: ChatStreamEvent): void {
  if (res.writableEnded || res.destroyed) return;
  res.write(`${JSON.stringify(event)}\n`);
}

export async function runHandler(
  label: string,
  res: express.Response,
  handler: () => Promise<void>,
): Promise<void> {
  try {
    await handler();
  } catch (err) {
    console.error(`[vitaflow-ai] ${label} handler crashed:`, err);
    if (res.headersSent) {
      sendEvent(res, { type: "error", message: "AI 服务内部错误" });
      res.end();
      return;
    }
    res.status(500).json({ type: "error", message: "AI 服务内部错误" });
  }
}
