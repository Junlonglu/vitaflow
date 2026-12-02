// 工具不直接写库，本轮产出的三类待确认状态独立累积，随 result 事件交由 FastAPI 落库。
export interface PendingChange {
  optimized_resume_data: unknown;
  suggestions: string[];
}

export interface AskedQuestion {
  question: string;
  hint?: string;
}

export interface TurnState {
  pendingChange: PendingChange | null;
  pendingFragments: Array<Record<string, unknown>> | null;
  askedQuestions: AskedQuestion[] | null;
}

export function createTurnState(): TurnState {
  return { pendingChange: null, pendingFragments: null, askedQuestions: null };
}
