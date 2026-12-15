
from types import SimpleNamespace

import pytest

from app.services.embeddings import EmbeddingService, EmbeddingError


class FakeEmbeddingsAPI:
    def create(self, model, input):
        return SimpleNamespace(
            data=[
                SimpleNamespace(index=i, embedding=[float(i), 0.5])
                for i, _ in enumerate(input)
            ]
        )


class FakeOpenAIClient:
    def __init__(self):
        self.embeddings = FakeEmbeddingsAPI()


def test_embed_texts_returns_vectors():
    service = EmbeddingService(client=FakeOpenAIClient())

    vectors = service.embed_texts(["refund policy", "working hours"])

    assert len(vectors) == 2
    assert all(isinstance(vector, list) for vector in vectors)


def test_empty_list_returns_empty_list():
    service = EmbeddingService(client=FakeOpenAIClient())

    assert service.embed_texts([]) == []


def test_blank_text_is_rejected():
    service = EmbeddingService(client=FakeOpenAIClient())

    with pytest.raises(ValueError, match="empty text"):
        service.embed_texts(["valid text", "  "])


def test_api_failure_is_wrapped():
    class BrokenEmbeddingsAPI:
        def create(self, model, input):
            raise RuntimeError("simulated API failure")

    client = SimpleNamespace(embeddings=BrokenEmbeddingsAPI())
    service = EmbeddingService(client=client)

    with pytest.raises(EmbeddingError, match="generation failed"):
        service.embed_texts(["some text"])
