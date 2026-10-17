
import json
from types import SimpleNamespace

import pytest

from app.models.email import EmailMessage
from app.services.email_classifier import EmailClassifier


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
        message_id="email-001",
        sender="hr@example.com",
        subject="Interview Invitation",
        body="Your interview is scheduled for Monday.",
    )


def test_classify_job_email(sample_email):
    client = FakeOpenAIClient(json.dumps({
        "category": "job",
        "priority": "high",
        "summary": "Interview invitation from HR.",
        "requires_human_review": False,
    }))

    result = EmailClassifier(client=client).classify(sample_email)

    assert result.category == "job"
    assert result.priority == "high"
    assert result.requires_human_review is True


def test_invalid_json_is_rejected(sample_email):
    classifier = EmailClassifier(client=FakeOpenAIClient("not valid JSON"))

    with pytest.raises(ValueError, match="invalid email classification"):
        classifier.classify(sample_email)


def test_invalid_category_is_rejected(sample_email):
    client = FakeOpenAIClient(json.dumps({
        "category": "unknown",
        "priority": "high",
        "summary": "Test message.",
        "requires_human_review": True,
    }))

    with pytest.raises(ValueError, match="invalid email classification"):
        EmailClassifier(client=client).classify(sample_email)


def test_empty_response_is_rejected(sample_email):
    classifier = EmailClassifier(client=FakeOpenAIClient(""))

    with pytest.raises(ValueError, match="empty classification"):
        classifier.classify(sample_email)

