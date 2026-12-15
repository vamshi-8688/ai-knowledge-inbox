
import pytest

from app.services.text_processor import chunk_text


def test_empty_text_returns_no_chunks():
    assert chunk_text("   ") == []


def test_short_text_returns_one_chunk():
    assert chunk_text("Hello RAG", 100, 10) == ["Hello RAG"]


def test_chunks_overlap():
    text = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    chunks = chunk_text(text, chunk_size=10, chunk_overlap=3)

    assert chunks[0] == "ABCDEFGHIJ"
    assert chunks[1] == "HIJKLMNOPQ"
    assert chunks[0][-3:] == chunks[1][:3]


def test_invalid_chunk_settings_are_rejected():
    with pytest.raises(ValueError):
        chunk_text("hello", chunk_size=10, chunk_overlap=10)


def test_chunks_respect_maximum_length():
    text = "A" * 250
    chunks = chunk_text(text, chunk_size=100, chunk_overlap=20)

    assert len(chunks) == 3
    assert all(len(chunk) <= 100 for chunk in chunks)
    assert "".join(chunks) != text  # Overlap intentionally duplicates text
