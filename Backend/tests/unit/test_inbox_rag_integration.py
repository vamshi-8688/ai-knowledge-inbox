
from app.models.email import EmailMessage
from app.models.email import EmailClassification
from app.services.inbox_workflow import InboxWorkflow


class FakeClassifier:
    def classify(self, email):
        return EmailClassification(
            category="support",
            priority="medium",
            summary="Customer asks about the refund policy",
            requires_human_review=True,
        )


class FakeAnswerService:
    def answer_question(self, question):
        assert "refund" in question.lower()
        return {
            "question": question,
            "answer": "Refunds are available within 30 days of purchase.",
            "sources": [
                {
                    "filename": "refund_policy.txt",
                    "chunk_index": 0,
                    "page": None,
                    "distance": 0.15,
                }
            ],
        }


class FakeDrafter:
    def draft_reply(self, email, knowledge_context=""):
        assert "Refunds are available within 30 days" in knowledge_context
        return {
            "draft": "You can request a refund within 30 days of purchase.",
            "sent": False,
        }


def test_inbox_uses_rag_evidence_to_draft_reply():
    email = EmailMessage(
        message_id="rag-integration-001",
        sender="customer@example.com",
        subject="Refund policy",
        body="Can I get a refund?",
    )

    workflow = InboxWorkflow(
        classifier=FakeClassifier(),
        drafter=FakeDrafter(),
        answer_service=FakeAnswerService(),
    )

    result = workflow.process_email(email)

    assert result["sources"][0]["filename"] == "refund_policy.txt"
    assert "30 days" in result["knowledge_context"]
    assert result["requires_human_approval"] is True
    assert result["sent"] is False
