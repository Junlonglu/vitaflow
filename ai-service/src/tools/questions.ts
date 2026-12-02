import { Type } from "typebox";
import { defineTool } from "@earendil-works/pi-coding-agent";
import type { AskedQuestion } from "./state.js";
import type { TurnState } from "./state.js";

export const MAX_ASKED_QUESTIONS = 3;

export function createAskUserTool(state: TurnState) {
  return defineTool({
    name: "ask_user",
    label: "补充信息",
    description:
      "简历里缺少关键事实（结果数字、职责范围、时间、奖项等级）导致无法下笔时，把要核实的问题一次性提交，" +
      "用户会在补充信息框里逐条回答。没有问题就不要调用。",
    parameters: Type.Object({
      questions: Type.Array(
        Type.Object({
          question: Type.String({ description: "要核实的问题，越具体越好" }),
          hint: Type.Optional(Type.String({ description: "填写示例或说明，帮助用户理解要答什么" })),
        }),
        { description: `问题清单，最多 ${MAX_ASKED_QUESTIONS} 个` },
      ),
    }),
    execute: async (
      _toolCallId,
      params: { questions?: Array<{ question?: string; hint?: string }> },
    ): Promise<{ content: Array<{ type: "text"; text: string }>; details: { ok: boolean; questions?: AskedQuestion[] } }> => {
      const raw = Array.isArray(params?.questions) ? params.questions : [];
      const questions: AskedQuestion[] = raw
        .map((item) => {
          const question = String(item?.question ?? "").trim();
          const hint = String(item?.hint ?? "").trim();
          return hint ? { question, hint } : { question };
        })
        .filter((item) => item.question)
        .slice(0, MAX_ASKED_QUESTIONS);
      if (!questions.length) {
        return {
          content: [{ type: "text", text: "没有有效的问题。请给出具体要核实的事实。" }],
          details: { ok: false },
        };
      }
      const existing = state.askedQuestions ?? [];
      const seen = new Set(existing.map((item) => item.question));
      const merged = [...existing];
      for (const item of questions) {
        if (!seen.has(item.question) && merged.length < MAX_ASKED_QUESTIONS) {
          seen.add(item.question);
          merged.push(item);
        }
      }
      state.askedQuestions = merged;
      return {
        content: [{ type: "text", text: `已向用户提出 ${questions.length} 个问题。请结束回合，等用户回答后再继续。` }],
        details: { ok: true, questions },
      };
    },
  });
}
