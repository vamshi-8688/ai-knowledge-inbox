
from openai import OpenAI

from app.core.config import settings


class EmbeddingError(RuntimeError):
    """Raised when embedding generation fails."""


class EmbeddingService:
    def __init__(self, client=None):
        if client is None:
            if not settings.openai_api_key:
                raise EmbeddingError(
                    "OPENAI_API_KEY is not configured."
                )

            client = OpenAI(api_key=settings.openai_api_key)

        self.client = client
        self.model = settings.embedding_model
        self.batch_size = settings.embedding_batch_size

        if self.batch_size <= 0:
            raise ValueError("Embedding batch size must be positive.")

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        if any(not text.strip() for text in texts):
            raise ValueError("Embedding input cannot contain empty text.")

        vectors = []

        try:
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start:start + self.batch_size]

                response = self.client.embeddings.create(
                    model=self.model,
                    input=batch,
                )

                ordered = sorted(
                    response.data,
                    key=lambda item: item.index,
                )

                vectors.extend(item.embedding for item in ordered)

        except Exception as exc:
            raise EmbeddingError(
                "Embedding generation failed. Check API access and retry."
            ) from exc

        if len(vectors) != len(texts):
            raise EmbeddingError(
                "The embedding API returned an unexpected number of vectors."
            )

        return vectors

    def embed_query(self, query: str) -> list[float]:
        if not query.strip():
            raise ValueError("Query cannot be empty.")

        return self.embed_texts([query])[0]
