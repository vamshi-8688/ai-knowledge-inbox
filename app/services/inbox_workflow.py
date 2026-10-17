
from app.models.email import EmailMessage
from app.services.email_classifier import EmailClassifier
from app.services.reply_drafter import ReplyDrafter
from app.services.answer_service import AnswerService


class InboxWorkflow:
    def __init__(
        self,
        classifier=None,
        drafter=None,
        answer_service=None,
    ):
        self.classifier = classifier or EmailClassifier()
        self.drafter = drafter or ReplyDrafter()
        self.answer_service = answer_service or AnswerService()

    def process_email(
        self,
        email: EmailMessage,
        knowledge_context: str | None = None,
    ) -> dict:
        # Step 1: Classify the email.
        classification = self.classifier.classify(email)

        # Step 2: Retrieve relevant knowledge if not supplied.
        if knowledge_context is None:
            question = (
                f"Email subject: {email.subject}\n"
                f"Email body: {email.body}\n"
                "Find relevant information that would help answer this email."
            )

            rag_result = self.answer_service.answer_question(question)
            sources = rag_result["sources"]

            if sources:
                knowledge_context = (
                    f"Retrieved document evidence:\n"
                    f"{rag_result['answer']}\n"
                    f"Sources: {sources}"
                )
            else:
                knowledge_context = (
                    "No sufficiently relevant document evidence was found. "
                    "Do not invent policies or facts."
                )
        else:
            sources = []

        # Step 3: Draft the reply using the available context.
        draft_result = self.drafter.draft_reply(
            email=email,
            knowledge_context=knowledge_context,
        )

        # Step 4: Require human approval; never send automatically.
        return {
            "message_id": email.message_id,
            "classification": classification.model_dump(),
            "knowledge_context": knowledge_context,
            "sources": sources,
            "draft": draft_result["draft"],
            "requires_human_approval": True,
            "sent": False,
        }
