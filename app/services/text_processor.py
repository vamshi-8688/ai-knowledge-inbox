
import re


def normalize_text(text: str) -> str:
    """Normalize extracted text while preserving paragraph boundaries."""

    if not text:
        return ""

    # Remove spaces and tabs at the beginning/end of each line.
    text = "\n".join(line.strip() for line in text.splitlines())

    # Remove spaces before newlines and normalize repeated spaces/tabs.
    text = re.sub(r"[ \t]+", " ", text)

    # Collapse 3 or more consecutive newlines into a paragraph break.
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def chunk_text(
    text: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[str]:
    """Split normalized text into overlapping, non-empty chunks."""

    text = normalize_text(text)

    if not text:
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if chunk_overlap < 0:
        raise ValueError("chunk_overlap cannot be negative")

    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end == len(text):
            break

        start = end - chunk_overlap

    return chunks


def chunk_pages(
    pages: list[dict],
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[dict]:
    """Split each page into chunks while preserving page numbers."""

    chunks = []

    for page_item in pages:
        page_chunks = chunk_text(
            text=page_item["text"],
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

        for chunk_index, chunk in enumerate(page_chunks):
            chunks.append({
                "text": chunk,
                "page": page_item.get("page"),
                "page_chunk_index": chunk_index,
            })

    return chunks
