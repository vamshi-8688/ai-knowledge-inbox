
from typing import Literal

from pydantic import BaseModel, Field


class ReplyApproval(BaseModel):
    message_id: str
    draft: str
    status: Literal[
        "pending",
        "approved",
        "rejected",
    ] = "pending"
    reviewer: str | None = None
    review_comment: str | None = None
    requires_human_approval: bool = True
    sent: bool = False


class ApprovalDecision(BaseModel):
    decision: Literal["approve", "reject"]
    reviewer: str = Field(min_length=1)
    comment: str | None = None
