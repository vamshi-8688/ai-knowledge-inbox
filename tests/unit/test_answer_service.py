
from unittest.mock import MagicMock

import pytest

from app.services.answer_service import AnswerService


def test_answer_uses_retrieved_context():
    vector_store = MagicMock()
    vector_store.search.return_value = [
        {
            "text": "Users can upload PDF documents.",
            "document_id": "doc-1",
            "filename": "requirements.pdf",
            "chunk_index": 0,
            "page": 1,
            "distance": 0.2,
        }
    ]

    client = MagicMock()
    client.chat.completions.create.return_value.choices = [
        MagicMock(
            message=MagicMock(
                content="Users can upload PDF documents. [Source 1]"
            )
        )
    ]

    service = AnswerService(
        vector_store=vector_store,
        client=client,
    )

    result = service.answer_question("What can users upload?")

    assert "PDF documents" in result["answer"]
    assert len(result["sources"]) == 1
    assert result["sources"][0]["filename"] == "requirements.pdf"
    client.chat.completions.create.assert_called_once()


def test_no_retrieved_documents_skips_llm():
    vector_store = MagicMock()
    vector_store.search.return_value = []

    client = MagicMock()

    service = AnswerService(
        vector_store=vector_store,
        client=client,
    )

    result = service.answer_question("What is this document about?")

    assert result["sources"] == []
    assert "could not find relevant information" in result["answer"].lower()
    client.chat.completions.create.assert_not_called()


def test_empty_question_is_rejected():
    service = AnswerService(
        vector_store=MagicMock(),
        client=MagicMock(),
    )

    with pytest.raises(ValueError, match="Question cannot be empty"):
        service.answer_question("   ")


def test_irrelevant_results_skip_llm(monkeypatch):
    from app.core.config import settings

    # Set a predictable relevance threshold for this test.
    monkeypatch.setattr(settings, "relevance_threshold", 0.35)

    vector_store = MagicMock()
    vector_store.search.return_value = [
        {
            "text": "The weather today is sunny.",
            "document_id": "doc-2",
            "filename": "weather.pdf",
            "chunk_index": 0,
            "page": 1,
            "distance": 0.85,
        }
    ]

    client = MagicMock()

    service = AnswerService(
        vector_store=vector_store,
        client=client,
    )

    result = service.answer_question("What is the refund policy?")

    assert "sufficiently relevant evidence" in result["answer"].lower()
    assert result["sources"] == []
    client.chat.completions.create.assert_not_called()
    
    
def test_answer_includes_source_citation():
    vector_store = MagicMock()
    vector_store.search.return_value = [
        {
            "text": "Refunds are available within 30 days.",
            "document_id": "doc-3",
            "filename": "refund_policy.pdf",
            "chunk_index": 2,
            "page": 3,
            "distance": 0.15,
        }
    ]

    client = MagicMock()
    client.chat.completions.create.return_value.choices = [
        MagicMock(
            message=MagicMock(
                content="Refunds are available within 30 days. [Source 1]"
            )
        )
    ]

    service = AnswerService(
        vector_store=vector_store,
        client=client,
    )

    result = service.answer_question("What is the refund period?")

    assert "[Source 1]" in result["answer"]

    # Verify the LLM was given the source label and document text.
    call_kwargs = client.chat.completions.create.call_args.kwargs
    user_message = call_kwargs["messages"][1]["content"]

    assert "[Source 1: refund_policy.pdf, chunk 2]" in user_message
    assert "Refunds are available within 30 days." in user_message

    assert result["sources"][0]["filename"] == "refund_policy.pdf"
    assert result["sources"][0]["page"] == 3