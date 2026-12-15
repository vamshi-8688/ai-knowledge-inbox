import pytest
from pydantic import ValidationError

from app.models.email import EmailMessage, EmailClassification


def test_email_message_creation():
    email = EmailMessage(
        message_id="email-001",
        sender="hr@example.com",
        subject="Interview Invitation",
        body="Your interview is scheduled for Monday.",
    )

    assert email.message_id == "email-001"
    assert email.sender == "hr@example.com"
    assert email.received_at is not None


def test_email_classification_creation():
    classification = EmailClassification(
        category="job",
        priority="high",
        summary="Interview invitation from HR.",
    )

    assert classification.category == "job"
    assert classification.priority == "high"
    assert classification.requires_human_review is True


def test_invalid_email_category_is_rejected():
    with pytest.raises(ValidationError):
        EmailClassification(
            category="unknown",
            priority="high",
            summary="Unknown category.",
        )


def test_invalid_priority_is_rejected():
    with pytest.raises(ValidationError):
        EmailClassification(
            category="job",
            priority="critical",
            summary="Invalid priority.",
        )