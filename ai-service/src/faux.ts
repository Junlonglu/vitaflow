import { registerFauxProvider, fauxAssistantMessage, fauxToolCall, getApiProvider } from "@earendil-works/pi-ai/compat";
import { ModelRuntime } from "@earendil-works/pi-coding-agent";
import type { ImageContent, Model } from "@earendil-works/pi-ai/compat";
import type { TaskType } from "./taskPrompts.js";

export interface FauxToolPlan {
  name: string;
  args: Record<string, unknown>;
}

export type FauxToolPlanStep = FauxToolPlan | FauxToolPlan[];

export interface FauxRuntime {
  kind: "faux";
  model: Model<string>;
  modelRuntime: ModelRuntime;
  prepare: (systemPrompt: string, message?: string, toolPlan?: FauxToolPlanStep, images?: ImageContent[]) => void;
  prepareTask: (task: TaskType, replyOverride?: string | string[]) => void;
  dispose: () => void;
}

function contentText(content: unknown): string {
  if (typeof content === "string") return content.trim();
  if (Array.isArray(content)) {
    return content
      .map((block) => (block && typeof block === "object" && (block as { type?: string }).type === "text" ? ((block as { text?: string }).text ?? "") : ""))
      .join("")
      .trim();
  }
  return "";
}

function replyFactory(systemPrompt: string) {
  return (context: { messages: Array<{ role: string; content: unknown }> }) => {
    const lastUser = [...context.messages].reverse().find((m) => m.role === "user");
    const text = contentText(lastUser?.content as unknown);
    return fauxAssistantMessage(
      `我已收到你的提问：「${text || "（空）"}」\n\n` +
        `这是 ResumeFlow 简历 AI 助手的回复。当前处于 Faux Provider 演示模式，未接入真实模型，` +
        `以上为确定性占位回复。整条「请求 → agent 会话 → 流式事件 → 回传」链路已经打通，` +
        `后续接入真实模型后即为真实回答。`,
    );
  };
}

function toolAdviceFactory() {
  return (context: { messages: Array<{ role: string; content: unknown }> }) => {
    const lastToolMessage = [...context.messages].reverse().find((m) => {
      if (m.role === "tool") return true;
      const content = Array.isArray(m.content) ? m.content : [];
      return content.some((block) => block && typeof block === "object" && (block as { type?: string }).type === "toolResult");
    });
    const summary = contentText(lastToolMessage?.content as unknown);
    return fauxAssistantMessage(
      `我已调用简历修改工具。${summary ? summary + "。" : "系统已生成一份待确认的修改方案。"}` +
        `\n\n请查看并确认该修改，确认后才会写入简历。`,
    );
  };
}

// 仅用于 faux 演示模式触发工具链；技能轮默认请求不写数据，留空走纯文本回复。
function detectToolPlan(message: string): FauxToolPlanStep | null {
  const basicsMatch = message.match(/把([^，。！？\s]+)改成([^，。！？\s]+)/);
  if (basicsMatch) {
    const subject = basicsMatch[1];
    const value = basicsMatch[2];
    let field: string | null = null;
    if (subject.includes("城市") || subject.includes("地点") || subject === "地方") field = "location";
    else if (subject.includes("电话") || subject.includes("手机")) field = "phone";
    else if (subject.includes("邮箱") || subject.includes("邮件")) field = "email";
    else if (subject.includes("薪资")) field = "expected_salary";
    else if (subject.includes("姓名") || subject === "名字") field = "name";
    else if (subject.includes("职位") || subject.includes("方向") || subject.includes("岗位")) field = "title";
    else if (subject.includes("学历")) field = "highest_degree";
    if (field) {
      return { name: "update_resume", args: { changes: [{ section: "basics", fields: { [field]: value } }] } };
    }
  }

  if (/(?:经历|项目|简历中|公司|项目经历)[^。！？]*(改成|改为)实习/.test(message)) {
    return {
      name: "update_resume",
      args: { changes: [{ section: "work", items: [{ id: "work_1", position: "实习生" }] }] },
    };
  }

  if (message.includes("信息库") || message.includes("以前做过")) {
    return { name: "search_library", args: { query: "" } };
  }

  return null;
}

function contextHasUserImage(context: { messages: Array<{ role: string; content: unknown }> }): boolean {
  const lastUser = [...context.messages].reverse().find((m) => m.role === "user");
  if (!Array.isArray(lastUser?.content)) return false;
  return lastUser.content.some(
    (block) => Boolean(block && typeof block === "object" && (block as { type?: string }).type === "image"),
  );
}

function imageChangePlan(): FauxToolPlan {
  return {
    name: "update_resume",
    args: {
      changes: [{ section: "work", items: [{ id: "work_1", description: "<p>【依据图片内容的工作描述】</p>" }] }],
    },
  };
}

function taskReply(task: TaskType): string {
  const base = {
    resume_data: {
      basics: {},
      layout: { section_order: ["basics"], hidden_sections: [], section_titles: {} },
    },
    language: "zh-CN",
    template_id: "tech",
    template_config: {},
    explanation: "Faux 演示模式生成的占位简历，未接入真实模型。",
  };
  if (task === "import_resume") {
    base.explanation = "Faux 演示模式导入的占位简历，未接入真实模型。";
  }
  return JSON.stringify(base, null, 2);
}

export async function createFauxRuntime(): Promise<FauxRuntime> {
  const faux = registerFauxProvider();
  const modelRuntime = await ModelRuntime.create({ modelsPath: null, allowModelNetwork: false });

  const m = faux.models[0];
  const providerId = m.provider;
  // createAgentSession 通过 ModelRuntime 解析鉴权，必须显式注册 faux provider 并直接注入
  // streamSimple（api-registry 查找可能在会话 reload 时失效）。
  const fauxApi = getApiProvider(faux.api)!;
  modelRuntime.registerProvider(providerId, {
    baseUrl: m.baseUrl,
    apiKey: "faux-key",
    api: faux.api,
    streamSimple: fauxApi.streamSimple,
    models: [
      {
        id: m.id,
        name: m.name,
        api: m.api,
        reasoning: m.reasoning,
        input: m.input,
        cost: m.cost,
        contextWindow: m.contextWindow,
        maxTokens: m.maxTokens,
        baseUrl: m.baseUrl,
      },
    ],
  });

  return {
    kind: "faux",
    model: faux.getModel(),
    modelRuntime,
    prepare: (systemPrompt: string, message = "", toolPlan?: FauxToolPlanStep, images?: ImageContent[]) => {
      const textPlan = toolPlan ?? detectToolPlan(message);
      if (textPlan) {
        const steps = Array.isArray(textPlan) ? textPlan : [textPlan];
        faux.setResponses([
          ...steps.map((step) => fauxAssistantMessage([fauxToolCall(step.name, step.args)])),
          toolAdviceFactory(),
        ]);
        return;
      }
      if (images?.length) {
        // 检查 pi 上下文里是否真有图片块，确保仅在 session.prompt 实际送达图片时走工具路径。
        const step = imageChangePlan();
        faux.setResponses([
          (context: { messages: Array<{ role: string; content: unknown }> }) =>
            contextHasUserImage(context)
              ? fauxAssistantMessage([fauxToolCall(step.name, step.args)])
              : replyFactory(systemPrompt)(context),
          toolAdviceFactory(),
        ]);
        return;
      }
      faux.setResponses([replyFactory(systemPrompt)]);
    },
    prepareTask: (task: TaskType, replyOverride?: string | string[]) => {
      const replies = Array.isArray(replyOverride) ? replyOverride : [replyOverride ?? taskReply(task)];
      faux.setResponses(replies.map((reply) => fauxAssistantMessage(reply)));
    },
    dispose: () => faux.unregister(),
  };
}
