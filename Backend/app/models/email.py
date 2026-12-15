from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class EmailMessage(BaseModel):
    message_id: str
    sender: str
    subject: str
    body: str
    received_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class EmailClassification(BaseModel):
    category: Literal[
        "work",
        "job",
        "billing",
        "support",
        "personal",
        "spam",
        "other",
    ]
    priority: Literal["low", "medium", "high", "urgent"]
    summary: str
    requires_human_review: bool = True