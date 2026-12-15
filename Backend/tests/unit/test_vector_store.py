
import pytest

from app.services.vector_store import VectorStore


class FakeEmbeddingService:
    def embed_texts(self, texts):
        return [[float(len(text)), 1.0, 0.5] for text in texts]

    def embed_query(self, query):
        return [float(len(query)), 1.0, 0.5]


@pytest.fixture
def store(tmp_path):
    return VectorStore(
        persist_directory=tmp_path / "chroma",
        embedding_service=FakeEmbeddingService(),
    )


def test_add_and_search_chunks(store):
    count = store.add_document(
        document_id="doc-1",
        filename="policy.txt",
        chunks=["Refunds are allowed within 30 days."],
    )

    results = store.search("refund policy", top_k=1)

    assert count == 1
    assert len(results) == 1
    assert results[0]["filename"] == "policy.txt"
    assert results[0]["document_id"] == "doc-1"


def test_reindex_replaces_old_chunks(store):
    store.add_document("doc-1", "policy.txt", ["Old policy text"])
    store.add_document("doc-1", "policy.txt", ["Updated policy text"])

    results = store.search("policy", top_k=5)

    assert len(results) == 1
    assert results[0]["text"] == "Updated policy text"


def test_delete_document(store):
    store.add_document(
        "doc-1", "policy.txt", ["Refund policy text"]
    )

    store.delete_document("doc-1")

    assert store.search("refund", top_k=5) == []


def test_reject_empty_chunks(store):
    with pytest.raises(ValueError, match="non-empty"):
        store.add_document("doc-1", "policy.txt", [" "])


def test_reject_invalid_top_k(store):
    with pytest.raises(ValueError, match="top_k"):
        store.search("refund", top_k=0)




def test_search_returns_relevant_document_text(store):
    store.add_document(
        document_id="refund-doc",
        filename="refund_policy.txt",
        chunks=[
            "Customers can request a refund within 30 days.",
            "Employees must submit timesheets every Friday.",
            "Refund requests require proof of purchase.",
        ],
    )

    results = store.search("refund request policy", top_k=2)

    assert len(results) == 2
    assert all(
        result["filename"] == "refund_policy.txt"
        for result in results
    )
    assert all(
        isinstance(result["text"], str) and result["text"].strip()
        for result in results
    )
    assert all(
        "distance" in result and isinstance(result["distance"], float)
        for result in results
    )

def test_get_document(store):
    document_id = "doc-123"

    store.add_document(
        document_id=document_id,
        filename="guide.txt",
        chunks=["Refunds are allowed within 30 days."],
        pages=[None],
        file_path="C:/uploads/guide.txt",
    )

    result = store.get_document(document_id)

    assert result is not None
    assert result["document_id"] == document_id
    assert result["filename"] == "guide.txt"
    assert result["file_path"] == "C:/uploads/guide.txt"
    assert result["chunk_count"] == 1