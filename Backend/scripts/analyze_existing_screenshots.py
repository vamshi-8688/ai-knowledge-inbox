import argparse
import json
from pathlib import Path

from app.services.knowledge.image_analyzer import analyze_screenshot
from app.services.knowledge.ingest_articles import ingest_articles


ROOT = Path(__file__).resolve().parents[1]
ARTICLES_DIR = ROOT / "data" / "knowledge_articles"


def save_article(path: Path, article: dict) -> None:
    temporary_path = path.with_suffix(".tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(article, file, indent=2, ensure_ascii=False)

    temporary_path.replace(path)


def find_article(article_url: str):
    for path in ARTICLES_DIR.glob("*.json"):
        with path.open("r", encoding="utf-8") as file:
            article = json.load(file)

        if article.get("url") == article_url:
            return path, article

    raise FileNotFoundError(
        f"Article not found in {ARTICLES_DIR}: {article_url}"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Analyze screenshots from one existing help article."
    )
    parser.add_argument("--article-url", required=True)
    parser.add_argument("--max-images", type=int, default=1)
    args = parser.parse_args()

    if args.max_images < 1 or args.max_images > 2:
        raise ValueError(
            "For this controlled backfill, max-images must be 1 or 2."
        )

    article_path, article = find_article(args.article_url)
    images = article.get("images", [])

    if not images:
        raise ValueError("This article contains no extracted images.")

    existing = article.get("image_insights", [])
    analyzed_urls = {
        item.get("image_url")
        for item in existing
        if isinstance(item, dict)
    }

    selected_images = [
        image for image in images
        if image.get("url") and image.get("url") not in analyzed_urls
    ][:args.max_images]

    if not selected_images:
        print("All eligible images already have saved insights.")
        return

    successful = 0

    for image in selected_images:
        image_url = image["url"]

        print(f"\nAnalyzing image: {image_url}")

        try:
            insight = analyze_screenshot(
                image_url=image_url,
                article_url=article["url"],
            )

            article.setdefault("image_insights", []).append(
                insight
            )
            save_article(article_path, article)
            successful += 1

            print("\nScreenshot insights:")
            print(insight["insights"])

        except Exception as exc:
            print(f"Image analysis failed: {exc}")

    if successful == 0:
        raise RuntimeError(
            "No screenshot was analyzed successfully. "
            "The article was not re-indexed."
        )

    print(
        f"\nSaved {successful} screenshot insight(s) "
        f"to {article_path}"
    )

    print("\nUpdating the existing Knowledge Brain index...")
    ingest_articles()


if __name__ == "__main__":
    main()
