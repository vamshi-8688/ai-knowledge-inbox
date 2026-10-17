
import pytest

from app.services.document_loader import (
    DocumentLoadError,
    load_document,
)


def test_load_valid_txt(tmp_path):
    file_path = tmp_path / "policy.txt"
    file_path.write_text(
        "Refunds are available within 30 days.",
        encoding="utf-8",
    )

    result = load_document(file_path)

    assert result["filename"] == "policy.txt"
    assert result["file_type"] == "txt"
    assert "30 days" in result["text"]


def test_reject_empty_file(tmp_path):
    file_path = tmp_path / "empty.txt"
    file_path.write_text("", encoding="utf-8")

    with pytest.raises(DocumentLoadError, match="empty"):
        load_document(file_path)


def test_reject_unsupported_file(tmp_path):
    file_path = tmp_path / "notes.docx"
    file_path.write_text("Example", encoding="utf-8")

    with pytest.raises(DocumentLoadError, match="Only PDF and TXT"):
        load_document(file_path)


def test_reject_oversized_file(tmp_path):
    file_path = tmp_path / "large.txt"
    file_path.write_text("123456789", encoding="utf-8")

    with pytest.raises(DocumentLoadError, match="maximum"):
        load_document(file_path, max_file_size_mb=0)
