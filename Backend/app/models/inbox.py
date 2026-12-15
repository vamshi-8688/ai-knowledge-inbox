from typing import Literal
from pydantic import BaseModel, Field, model_validator


EmailCategory = Literal[
    "work", "job", "billing", "support", "personal", "spam", "other"
]


class ReplyApproval(BaseModel):
    message_id: str
    draft: str
    category: EmailCategory = "other"
    status: Literal["pending", "approved", "rejected"] = "pending"
    reviewer: str | None = None
    review_comment: str | None = None
    final_reply: str | None = None
    was_edited: bool = False
    requires_human_approval: bool = True
    sent: bool = False


class ApprovalDecision(BaseModel):
    decision: Literal["approve", "reject"]
    reviewer: str = Field(min_length=1, max_length=200)
    comment: str | None = Field(default=None, max_length=2000)
    edited_reply: str | None = Field(default=None, max_length=20000)

    @model_validator(mode="after")
    def validate_edited_reply(self):
        if self.edited_reply is not None and not self.edited_reply.strip():
            raise ValueError("Edited reply cannot be empty.")
        if self.decision == "reject" and self.edited_reply is not None:
            raise ValueError("A rejected reply cannot include edited text.")
        return self
