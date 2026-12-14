
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime, timezone

from app.core.config import settings
from app.services.text_processor import chunk_text
from app.services.vector_store import VectorStore


ROOT = Path(__file__).resolve().parents[3]
ARTICLES_DIR = ROOT / "data" / "knowledge_articles"
MANIFEST_PATH = ROOT / "data" / "knowledge_manifest.json"

ALLOWED_HOST = "support.brilliantdirectories.com"


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_manifest(manifest: dict) -> None:
    temporary_path = MANIFEST_PATH.with_suffix(".tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2, ensure_ascii=False)

    temporary_path.replace(MANIFEST_PATH)


def stable_document_id(url: str) -> str:
    return "web_" + hashlib.sha256(url.encode("utf-8")).hexdigest()


def get_article_hash(article: dict, text: str) -> str:
    base_hash = article.get("content_hash") or hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    image_insights = article.get("image_insights", [])

    if not image_insights:
        return base_hash

    insights_text = "\n".join(
        item.get("insights", "").strip()
        for item in image_insights
        if isinstance(item, dict) and item.get("insights")
    )

    combined = base_hash + "\n" + insights_text

    return hashlib.sha256(combined.encode("utf-8")).hexdigest()


def is_valid_website_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname == ALLOWED_HOST
            and parsed.path.startswith("/support/")
        )
    except Exception:
        return False


def ingest_articles() -> None:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Manifest not found: {MANIFEST_PATH}")

    if not ARTICLES_DIR.exists():
        raise FileNotFoundError(f"Articles directory not found: {ARTICLES_DIR}")

    manifest = load_json(MANIFEST_PATH)
    pages = manifest.get("pages", {})

    if not isinstance(pages, dict):
        raise ValueError("Manifest 'pages' must be a dictionary.")

    vector_store = VectorStore()

    indexed = 0
    skipped = 0
    failed = 0
    removed = 0

    active_urls = set(pages.keys())

    print(f"Active manifest articles: {len(active_urls)}")

    # Process only articles referenced by the active sitemap manifest.
    for index, (url, page_entry) in enumerate(pages.items(), start=1):
        try:
            if not is_valid_website_url(url):
                print(f"Skipping invalid website URL: {url}")
                skipped += 1
                continue

            filename = page_entry.get("article_file")

            if not filename:
                print(f"Missing article_file in manifest: {url}")
                failed += 1
                continue

            # Only allow a filename, not an arbitrary filesystem path.
            article_filename = Path(filename).name

            if article_filename != filename:
                print(f"Invalid article filename: {filename}")
                failed += 1
                continue

            article_path = ARTICLES_DIR / article_filename

            if not article_path.exists():
                print(f"Article file not found: {article_path}")
                failed += 1
                continue

            article = load_json(article_path)

            article_url = article.get("url", "").strip()

            if article_url != url:
                print(f"URL mismatch in article file: {article_filename}")
                failed += 1
                continue

            title = article.get("title", "").strip()
            text = article.get("text", "").strip()

            if not text:
                print(f"Empty article text: {article_filename}")
                skipped += 1
                continue

            # Include screenshot insights if they have been generated.
            combined_text = text

            for item in article.get("image_insights", []):
                if isinstance(item, dict):
                    insight = item.get("insights", "").strip()

                    if insight:
                        combined_text += (
                            "\n\nScreenshot insights:\n" + insight
                        )

            content_hash = get_article_hash(article, text)
            document_id = stable_document_id(url)

            existing_document = vector_store.get_document(document_id)

            # Skip unchanged articles that are already indexed.
            if (
                page_entry.get("indexed_hash") == content_hash
                and existing_document is not None
            ):
                skipped += 1
                continue

            chunks = chunk_text(
                combined_text,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
            )

            if not chunks:
                print(f"No chunks generated: {article_filename}")
                skipped += 1
                continue

            vector_store.add_document(
                document_id=document_id,
                filename=title or article_filename,
                chunks=chunks,
                source_url=url,
                file_path=str(article_path),
            )

            page_entry["indexed_hash"] = content_hash
            page_entry["document_id"] = document_id
            page_entry["indexed_chunk_count"] = len(chunks)
            page_entry["indexed_at"] = datetime.now(
                timezone.utc
            ).isoformat()

            indexed += 1

        except Exception as exc:
            failed += 1
            print(f"Failed to ingest {url}: {exc}")

        # Save progress periodically.
        if index % 10 == 0:
            save_manifest(manifest)

        if index % 100 == 0:
            print(
                f"Progress: {index}/{len(pages)} "
                f"| indexed={indexed} "
                f"| skipped={skipped} "
                f"| failed={failed}"
            )

    # Remove only stale website documents.
    # Uploaded PDFs/TXT files have no website source URL and are preserved.
    for document in vector_store.list_documents():
        document_id = document.get("document_id", "")
        source_url = document.get("source_url", "")

        if (
            document_id.startswith("web_")
            and source_url
            and is_valid_website_url(source_url)
            and source_url not in active_urls
        ):
            try:
                vector_store.delete_document(document_id)
                removed += 1
                print(f"Removed stale website article: {source_url}")
            except Exception as exc:
                failed += 1
                print(f"Failed to remove {source_url}: {exc}")

    save_manifest(manifest)

    print("\n========== INGESTION SUMMARY ==========")
    print(f"Active articles: {len(pages)}")
    print(f"Indexed or updated: {indexed}")
    print(f"Skipped: {skipped}")
    print(f"Removed stale website documents: {removed}")
    print(f"Failed: {failed}")
    print("Uploaded documents were not targeted for deletion.")
    print("=======================================")


if __name__ == "__main__":
    ingest_articles()
