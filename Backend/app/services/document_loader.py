
from pathlib import Path

from pypdf import PdfReader


SUPPORTED_EXTENSIONS = {".pdf", ".txt"}


class DocumentLoadError(ValueError):
    """Raised when a document cannot be safely loaded."""


def load_document(
    file_path: str | Path,
    max_file_size_mb: int = 10,
) -> dict:
    path = Path(file_path)

    if not path.is_file():
        raise DocumentLoadError("File does not exist.")

    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise DocumentLoadError("Only PDF and TXT files are supported.")

    if path.stat().st_size == 0:
        raise DocumentLoadError("File is empty.")

    max_bytes = max_file_size_mb * 1024 * 1024
    if path.stat().st_size > max_bytes:
        raise DocumentLoadError("File exceeds the maximum allowed size.")

    try:
        page_contents = []

        if path.suffix.lower() == ".txt":
            text = path.read_text(encoding="utf-8-sig").strip()

            if text:
                page_contents.append({
                    "page": None,
                    "text": text,
                })

        else:
            reader = PdfReader(str(path))

            if reader.is_encrypted:
                raise DocumentLoadError(
                    "Encrypted PDFs are not supported."
                )

            for page_number, page in enumerate(
                reader.pages, start=1
            ):
                page_text = (page.extract_text() or "").strip()

                if page_text:
                    page_contents.append({
                        "page": page_number,
                        "text": page_text,
                    })

        text = "\n\n".join(
            item["text"] for item in page_contents
        ).strip()

    except DocumentLoadError:
        raise
    except Exception as exc:
        raise DocumentLoadError(
            "Unable to read this document."
        ) from exc

    if not text:
        raise DocumentLoadError(
            "No extractable text found in the document."
        )

    return {
        "filename": path.name,
        "file_type": path.suffix.lower().lstrip("."),
        "text": text,
        "pages": page_contents,
        "character_count": len(text),
    }
