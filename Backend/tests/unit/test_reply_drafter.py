
from types import SimpleNamespace

import pytest

from app.models.email import EmailMessage
from app.services.reply_drafter import ReplyDrafter


class FakeOpenAIClient:
    def __init__(self, content):
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(content=content)
                        )
                    ]
                )
            )
        )


@pytest.fixture
def sample_email():
    return EmailMessage(
        message_id="email-002",
        sender="customer@example.com",
        subject="Refund request",
        body="Could you explain your refund policy?",
    )


def test_draft_reply_requires_approval(sample_email):
    client = FakeOpenAIClient(
        "Thank you for contacting us. Our team will confirm the refund policy."
    )

    result = ReplyDrafter(client=client).draft_reply(
        sample_email,
        knowledge_context="No verified refund policy is available.",
    )

    assert result["message_id"] == "email-002"
    assert result["subject"] == "Re: Refund request"
    assert "Thank you" in result["draft"]
    assert result["requires_human_approval"] is True
    assert result["sent"] is False


def test_empty_email_body_is_rejected():
    email = EmailMessage(
        message_id="email-003",
        sender="customer@example.com",
        subject="Question",
        body="   ",
    )

    drafter = ReplyDrafter(client=FakeOpenAIClient("Draft"))

    with pytest.raises(ValueError, match="Email body cannot be empty"):
        drafter.draft_reply(email)


def test_empty_ai_reply_is_rejected(sample_email):
    drafter = ReplyDrafter(client=FakeOpenAIClient(""))

    with pytest.raises(ValueError, match="empty reply draft"):
        drafter.draft_reply(sample_email)
