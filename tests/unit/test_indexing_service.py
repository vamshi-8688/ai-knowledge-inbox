
from app.services.indexing_service import IndexingService


class FakeVectorStore:
    def __init__(self):
        self.saved_documents = []

    def add_document(
        self,
        document_id,
        filename,
        chunks,
        pages=None,
        file_path=None,
    ):
        self.saved_documents.append({
            "document_id": document_id,
            "filename": filename,
            "chunks": chunks,
            "pages": pages,
            "file_path": file_path,
        })
        return len(chunks)


def test_index_file_stores_chunks(tmp_path):
    file_path = tmp_path / "policy.txt"
    file_path.write_text(
        "Refunds are allowed within 30 days. "
        "Customers must provide a receipt.",
        encoding="utf-8",
    )

    fake_store = FakeVectorStore()
    service = IndexingService(vector_store=fake_store)

    result = service.index_file(file_path)

    assert result["status"] == "indexed"
    assert result["filename"] == "policy.txt"
    assert result["chunk_count"] >= 1
    assert len(fake_store.saved_documents) == 1
    assert fake_store.saved_documents[0]["chunks"]


def test_index_file_returns_document_metadata(tmp_path):
    file_path = tmp_path / "guide.txt"
    file_path.write_text(
        "This is a sample guide.",
        encoding="utf-8",
    )

    service = IndexingService(vector_store=FakeVectorStore())
    result = service.index_file(file_path)

    assert result["file_type"] == "txt"
    assert result["character_count"] == len("This is a sample guide.")
    assert result["document_id"]


def test_index_file_rejects_missing_file(tmp_path):
    service = IndexingService(vector_store=FakeVectorStore())

    try:
        service.index_file(tmp_path / "missing.txt")
        assert False, "Expected a missing-file error"
    except ValueError as exc:
        assert "exist" in str(exc).lower()


def test_index_file_detects_duplicate_content(tmp_path):
    file_path = tmp_path / "policy.txt"
    file_path.write_text(
        "Refunds are allowed within 30 days.",
        encoding="utf-8",
    )

    class DuplicateAwareFakeVectorStore(FakeVectorStore):
        def list_documents(self):
            return [
                {"document_id": doc["document_id"]}
                for doc in self.saved_documents
            ]

        def get_document(self, document_id):
            for doc in self.saved_documents:
                if doc["document_id"] == document_id:
                    return {
                        "document_id": doc["document_id"],
                        "filename": doc["filename"],
                        "file_path": doc["file_path"],
                        "chunk_count": len(doc["chunks"]),
                    }
            return None

    fake_store = DuplicateAwareFakeVectorStore()
    service = IndexingService(vector_store=fake_store)

    # First indexing should create a document.
    first_result = service.index_file(file_path)

    # Same content with a different display filename should be detected.
    second_result = service.index_file(
        file_path,
        original_filename="renamed_policy.txt",
    )

    assert first_result["status"] == "indexed"
    assert second_result["status"] == "already_indexed"
    assert first_result["document_id"] == second_result["document_id"]
    assert len(fake_store.saved_documents) == 1
