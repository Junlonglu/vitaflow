from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, StrictInt, field_validator


class GenerateResumeRequest(BaseModel):
    target_position: str
    language: str = "zh-CN"
    personal_info: str = ""
    basics: dict[str, Any] = Field(default_factory=dict)
    education: str = ""
    skills: list[str] = Field(default_factory=list)
    projects: str = ""
    work: str = ""
    awards: str = ""
    expected_location: str = ""
    expected_salary: str = ""
    status: str = ""
    style: str = "技术型"


class FlowPointRedeemRequest(BaseModel):
    code: str


class UpdateResumeRequest(BaseModel):
    """统一写入请求：Agent 的 update_resume 工具只发这一种形状。

    ``updates`` 与旧 propose_change 的 ``updates`` 同构（section / proposed / removed_ids），
    ``from_library`` 是信息库条目 id。两者可以同时出现：先并入信息库内容，再按模块合并
    改动，最后统一做一次数值守卫与变更摘要。
    """

    user_id: StrictInt
    resume_id: StrictInt
    # 本轮对话所属会话：缺省时路由里显式报错（避免英文 422 且防止跨会话读脏上下文）。
    session_id: Optional[StrictInt] = None
    updates: list[dict[str, Any]] = Field(default_factory=list)
    from_library: list[int] = Field(default_factory=list)
    # 本轮已生成的待确认快照（Node 侧 state.pendingChange 原样回传），用于同轮多次叠加。
    base_resume_data: Optional[dict[str, Any]] = None


class SearchEvidenceItem(BaseModel):
    title: str = ""
    url: str = ""
    snippet: str = ""


class SearchEvidenceRequest(BaseModel):
    user_id: StrictInt
    resume_id: StrictInt
    query: str
    results: list[SearchEvidenceItem] = Field(default_factory=list)


class AiServiceUsageEntry(BaseModel):
    provider: str
    model: str
    requests: int = Field(default=1, ge=1)
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    total_tokens: int = 0


class ToolQualityStep(BaseModel):
    """写入 AiTask 事实表的无内容工具质量步骤（删简历后仍保留，不含简历正文）。"""

    name: str = Field(max_length=60)
    status: Literal["end"]
    ok: bool
    duration_ms: int | None = Field(default=None, ge=0)
    category: str | None = Field(default=None, max_length=30)
    reason: str | None = None

    @field_validator("reason", mode="after")
    @classmethod
    def _clamp_reason(cls, value: str | None) -> str | None:
        # 辅助字段超限仅截断，不拒整份计费上报。
        return value[:60] if value else value


class TurnTiming(BaseModel):
    """回合耗时分解（毫秒）；辅助数据放宽校验，避免因异常值导致计费上报 422。"""

    first_token_ms: float | None = Field(default=None, allow_inf_nan=False)
    tool_ms: float | None = Field(default=None, allow_inf_nan=False)
    total_ms: float | None = Field(default=None, allow_inf_nan=False)
    loader_ms: float | None = Field(default=None, allow_inf_nan=False)
    session_create_ms: float | None = Field(default=None, allow_inf_nan=False)
    provider_ttfb_ms: float | None = Field(default=None, allow_inf_nan=False)


class AiServiceUsageRequest(BaseModel):
    """ai-service 回合结束后上报的用量与质量统计；status="failed" 仅记失败不计费。"""

    user_id: StrictInt
    resume_id: StrictInt | None = None
    turn_id: StrictInt | None = Field(default=None, ge=1)
    feature: str | None = None
    tool_calls: int = Field(default=0, ge=0)
    status: str | None = None
    error_message: str | None = None
    usage: list[AiServiceUsageEntry] = Field(default_factory=list)
    tool_quality: list[ToolQualityStep] = Field(default_factory=list)
    turn_timing: TurnTiming | None = None
    requested_ref: str | None = None

    @field_validator("tool_quality", mode="after")
    @classmethod
    def _cap_tool_quality(cls, value: list[ToolQualityStep]) -> list[ToolQualityStep]:
        return value[:50]


class AiServiceTraceRequest(BaseModel):
    """Agent L1 轨迹上报体；events 保持 dict 结构以便扩展字段而不触发 422。"""

    trace_id: str = Field(min_length=8, max_length=64)
    turn_id: StrictInt | None = None
    session_id: StrictInt | None = None
    user_id: StrictInt
    resume_id: StrictInt | None = None
    outcome: Literal["ok", "failed"] | None = None
    model: str | None = None
    prompt_versions: dict[str, Any] = Field(default_factory=dict)
    events: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("model", mode="after")
    @classmethod
    def _clamp_model(cls, value: str | None) -> str | None:
        return value[:120] if value else value

    @field_validator("events", mode="after")
    @classmethod
    def _cap_events(cls, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return value[:200]
