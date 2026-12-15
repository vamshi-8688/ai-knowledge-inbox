from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.main import app
from app.services.inbox_workflow import InboxWorkflow


def test_inbox_workflow_end_to_end(monkeypatch):
    classifier = Mock()
    classifier.classify.return_value.model_dump.return_value = {
        "category": "billing",
        "priority": "medium",
        "summary": "Customer asks about a refund.",
        "requires_human_review": True,
    }

    answer_service = Mock()
    answer_service.answer_question.return_value = {
        "answer": (
            "Customers can request a refund within 30 days. "
            "[Source 1]"
        ),
        "sources": [
            {
                "filename": "refund_policy.txt",
                "chunk_index": 0,
                "page": None,
                "distance": 0.2,
            }
        ],
    }

    drafter = Mock()
    drafter.draft_reply.return_value = {
        "draft": "You can request a refund within 30 days.",
        "message_id": "integration-test-001",
        "requires_human_approval": True,
        "sent": False,
    }

    workflow = InboxWorkflow(
        classifier=classifier,
        drafter=drafter,
        answer_service=answer_service,
    )

    from app.models.email import EmailMessage

    email = EmailMessage(
        message_id="integration-test-001",
        sender="customer@example.com",
        subject="Refund policy",
        body="Can I get a refund within 30 days?",
    )

    result = workflow.process_email(email)

    assert result["classification"]["category"] == "billing"
    assert result["sources"][0]["filename"] == "refund_policy.txt"
    assert "30 days" in result["draft"]
    assert result["requires_human_approval"] is True
    assert result["sent"] is False

    classifier.classify.assert_called_once()
    answer_service.answer_question.assert_called_once()
    drafter.draft_reply.assert_called_once()