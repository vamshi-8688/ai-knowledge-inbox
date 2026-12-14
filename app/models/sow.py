from typing import Literal

from pydantic import BaseModel, Field


class SOWRequest(BaseModel):
    project_id: str = Field(min_length=1, max_length=120)
    client_name: str = Field(min_length=1, max_length=200)
    transcript: str = Field(min_length=1, max_length=100000)
    product_settings_to_check: list[str] = Field(default_factory=list, max_length=30)


class TranscriptAnalysis(BaseModel):
    project_goal: str
    requirements: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    product_settings_to_verify: list[str] = Field(default_factory=list)


class ClarificationResult(BaseModel):
    questions: list[str] = Field(default_factory=list)
    ready_for_scoping: bool = False


class TaskEstimate(BaseModel):
    task: str
    description: str
    role: str
    estimated_hours: float = Field(ge=0, le=10000)
    confidence: Literal["low", "medium", "high"] = "medium"
    rationale: str


class ScopeResult(BaseModel):
    title: str
    summary: str
    deliverables: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    milestones: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)


class SettingVerification(BaseModel):
    setting: str
    status: Literal["verified", "unverified", "conflicting"]
    answer: str
    sources: list[dict] = Field(default_factory=list)


class ChangeItem(BaseModel):
    change_type: Literal["added", "changed", "removed", "out_of_scope", "unchanged"]
    description: str
    impact: str
    requires_estimate_update: bool = False


class ProposalDraft(BaseModel):
    title: str
    executive_summary: str
    scope: ScopeResult
    tasks: list[TaskEstimate] = Field(default_factory=list)
    total_estimated_hours: float = Field(ge=0)
    timeline: str
    assumptions: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    product_settings: list[SettingVerification] = Field(default_factory=list)
    approval_status: Literal["pending_approval", "approved", "rejected"] = (
        "pending_approval"
    )


class SOWRecord(BaseModel):
    project_id: str
    client_name: str
    transcript: str
    analysis: TranscriptAnalysis
    clarification: ClarificationResult
    proposal: ProposalDraft
    approval_status: Literal["pending_approval", "approved", "rejected"] = (
        "pending_approval"
    )
    reviewer: str | None = None
    review_comment: str | None = None
    follow_up_changes: list[ChangeItem] = Field(default_factory=list)


class SOWApprovalRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reviewer: str = Field(min_length=1, max_length=200)
    comment: str | None = Field(default=None, max_length=2000)


class FollowUpRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=100000)
