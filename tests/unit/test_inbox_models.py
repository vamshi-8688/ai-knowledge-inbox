
import pytest
from pydantic import ValidationError

from app.models.inbox import ReplyApproval, ApprovalDecision


def test_reply_starts_pending():
    reply = ReplyApproval(
        message_id="email-201",
        draft="Thank you for contacting us.",
    )

    assert reply.status == "pending"
    assert reply.sent is False
    assert reply.requires_human_approval is True


def test_approval_decision_is_validated():
    decision = ApprovalDecision(
        decision="approve",
        reviewer="Vamshi",
        comment="Reply reviewed.",
    )

    assert decision.decision == "approve"
    assert decision.reviewer == "Vamshi"


def test_invalid_decision_is_rejected():
    with pytest.raises(ValidationError):
        ApprovalDecision(
            decision="send",
            reviewer="Vamshi",
        )


def test_empty_reviewer_is_rejected():
    with pytest.raises(ValidationError):
        ApprovalDecision(
            decision="approve",
            reviewer="",
        )
