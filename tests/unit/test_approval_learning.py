import pytest

from app.models.inbox import ApprovalDecision, ReplyApproval
from app.services.approval_service import ApprovalService


@pytest.fixture
def service(tmp_path):
    return ApprovalService(db_path=str(tmp_path / "learning_test.db"))


def approve_and_send(service, message_id, category="support", edited_reply=None):
    service.create_pending(
        ReplyApproval(
            message_id=message_id,
            draft="Thank you for contacting support.",
            category=category,
        )
    )
    service.review(
        message_id,
        ApprovalDecision(
            decision="approve",
            reviewer="Reviewer",
            edited_reply=edited_reply,
        ),
    )
    return service.mark_sent(message_id)


def test_unchanged_sent_replies_increment_category_streak(service):
    approve_and_send(service, "support-1")
    approve_and_send(service, "support-2")

    status = service.get_autonomy()
    support = next(item for item in status if item["category"] == "support")

    assert support["consecutive_unchanged_sent"] == 2
    assert support["enabled"] is False


def test_twenty_unchanged_sent_replies_enable_category(service):
    for number in range(20):
        approve_and_send(service, f"support-{number}")

    status = service.get_autonomy()
    support = next(item for item in status if item["category"] == "support")

    assert support["consecutive_unchanged_sent"] == 20
    assert support["enabled"] is True


def test_autonomy_is_separate_for_each_category(service):
    for number in range(20):
        approve_and_send(service, f"billing-{number}", category="billing")

    approve_and_send(service, "job-1", category="job")

    status = {item["category"]: item for item in service.get_autonomy()}

    assert status["billing"]["enabled"] is True
    assert status["job"]["consecutive_unchanged_sent"] == 1
    assert status["job"]["enabled"] is False


def test_human_edit_resets_category_streak_and_revokes_autonomy(service):
    for number in range(20):
        approve_and_send(service, f"support-{number}")

    service.create_pending(
        ReplyApproval(
            message_id="support-edited",
            draft="Thank you for contacting support.",
            category="support",
        )
    )
    service.review(
        "support-edited",
        ApprovalDecision(
            decision="approve",
            reviewer="Reviewer",
            edited_reply="We appreciate your message. Our team will help.",
        ),
    )

    status = next(
        item for item in service.get_autonomy()
        if item["category"] == "support"
    )

    assert status["consecutive_unchanged_sent"] == 0
    assert status["enabled"] is False
    assert status["revoked_reason"] == "Human reviewer edited the draft."


def test_rejection_resets_category_streak(service):
    approve_and_send(service, "support-1")

    service.create_pending(
        ReplyApproval(
            message_id="support-rejected",
            draft="Draft reply.",
            category="support",
        )
    )
    service.review(
        "support-rejected",
        ApprovalDecision(
            decision="reject",
            reviewer="Reviewer",
            comment="Incorrect information.",
        ),
    )

    status = next(
        item for item in service.get_autonomy()
        if item["category"] == "support"
    )

    assert status["consecutive_unchanged_sent"] == 0
    assert status["enabled"] is False


def test_pending_reply_cannot_be_marked_sent(service):
    service.create_pending(
        ReplyApproval(
            message_id="pending-1",
            draft="Draft reply.",
            category="support",
        )
    )

    with pytest.raises(ValueError, match="Only approved replies"):
        service.mark_sent("pending-1")


def test_reply_cannot_be_marked_sent_twice(service):
    approve_and_send(service, "support-once")

    with pytest.raises(ValueError, match="already been marked as sent"):
        service.mark_sent("support-once")


def test_edited_approved_reply_does_not_increment_streak(service):
    approve_and_send(
        service,
        "support-edited-send",
        edited_reply="A human-edited final response.",
    )

    status = next(
        item for item in service.get_autonomy()
        if item["category"] == "support"
    )

    assert status["consecutive_unchanged_sent"] == 0
    assert status["enabled"] is False


def test_feedback_is_persisted_for_human_review(service):
    service.create_pending(
        ReplyApproval(
            message_id="feedback-1",
            draft="Original reply.",
            category="billing",
        )
    )
    service.review(
        "feedback-1",
        ApprovalDecision(
            decision="approve",
            reviewer="Reviewer",
            edited_reply="Improved reply.",
            comment="Clarified the billing explanation.",
        ),
    )

    import sqlite3

    with sqlite3.connect(service.db_path) as connection:
        row = connection.execute(
            """
            SELECT category, original_draft, final_reply,
                   was_edited, decision
            FROM reply_feedback WHERE message_id = ?
            """,
            ("feedback-1",),
        ).fetchone()

    assert row == (
        "billing",
        "Original reply.",
        "Improved reply.",
        1,
        "approve",
    )
