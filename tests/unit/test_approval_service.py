
import pytest

from app.models.inbox import ApprovalDecision, ReplyApproval
from app.services.approval_service import ApprovalService


@pytest.fixture
def service(tmp_path):
    return ApprovalService(db_path=str(tmp_path / "test_inbox.db"))


@pytest.fixture
def pending_reply():
    return ReplyApproval(
        message_id="email-301",
        draft="Thank you for contacting us.",
    )


def test_create_pending_reply(service, pending_reply):
    result = service.create_pending(pending_reply)

    assert result.status == "pending"
    assert result.sent is False

    stored = service.get_reply("email-301")
    assert stored is not None
    assert stored.draft == "Thank you for contacting us."


def test_approve_reply(service, pending_reply):
    service.create_pending(pending_reply)

    decision = ApprovalDecision(
        decision="approve",
        reviewer="Vamshi",
        comment="Reviewed and approved.",
    )

    result = service.review("email-301", decision)

    assert result.status == "approved"
    assert result.reviewer == "Vamshi"
    assert result.sent is False


def test_reject_reply(service, pending_reply):
    service.create_pending(pending_reply)

    decision = ApprovalDecision(
        decision="reject",
        reviewer="Vamshi",
        comment="Please revise the wording.",
    )

    result = service.review("email-301", decision)

    assert result.status == "rejected"
    assert result.sent is False


def test_reviewing_unknown_reply_fails(service):
    decision = ApprovalDecision(
        decision="approve",
        reviewer="Vamshi",
    )

    with pytest.raises(ValueError, match="Reply not found"):
        service.review("missing-email", decision)


def test_second_review_is_rejected(service, pending_reply):
    service.create_pending(pending_reply)

    service.review(
        "email-301",
        ApprovalDecision(decision="approve", reviewer="Vamshi"),
    )

    with pytest.raises(ValueError, match="Only pending replies"):
        service.review(
            "email-301",
            ApprovalDecision(decision="reject", reviewer="Vamshi"),
        )
