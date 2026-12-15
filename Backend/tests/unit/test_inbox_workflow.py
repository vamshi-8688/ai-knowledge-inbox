
from app.models.email import EmailMessage, EmailClassification
from app.services.inbox_workflow import InboxWorkflow


class FakeClassifier:
    def classify(self, email):
        return EmailClassification(
            category="job",
            priority="high",
            summary="Interview invitation from HR.",
        )


class FakeDrafter:
    def draft_reply(self, email, knowledge_context=""):
        return {
            "message_id": email.message_id,
            "subject": f"Re: {email.subject}",
            "draft": "Thank you for the interview invitation.",
            "requires_human_approval": True,
            "sent": False,
        }


def test_workflow_classifies_and_drafts_reply():
    email = EmailMessage(
        message_id="email-101",
        sender="hr@example.com",
        subject="Interview Invitation",
        body="Your interview is scheduled for Monday.",
    )

    workflow = InboxWorkflow(
        classifier=FakeClassifier(),
        drafter=FakeDrafter(),
    )

    result = workflow.process_email(email)

    assert result["message_id"] == "email-101"
    assert result["classification"]["category"] == "job"
    assert result["classification"]["priority"] == "high"
    assert result["draft"] == "Thank you for the interview invitation."


def test_workflow_requires_human_approval():
    email = EmailMessage(
        message_id="email-102",
        sender="customer@example.com",
        subject="Question",
        body="I have a question.",
    )

    workflow = InboxWorkflow(
        classifier=FakeClassifier(),
        drafter=FakeDrafter(),
    )

    result = workflow.process_email(email)

    assert result["requires_human_approval"] is True
    assert result["sent"] is False


def test_workflow_passes_knowledge_context():
    class ContextCheckingDrafter:
        def draft_reply(self, email, knowledge_context=""):
            assert knowledge_context == "Verified refund policy"
            return {
                "draft": "Our team can help with your request.",
                "sent": False,
            }

    email = EmailMessage(
        message_id="email-103",
        sender="customer@example.com",
        subject="Refund",
        body="What is your refund policy?",
    )

    workflow = InboxWorkflow(
        classifier=FakeClassifier(),
        drafter=ContextCheckingDrafter(),
    )

    result = workflow.process_email(
        email,
        knowledge_context="Verified refund policy",
    )

    assert result["draft"] == "Our team can help with your request."
    assert result["sent"] is False
