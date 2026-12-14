
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


SITEMAP_URL = "https://support.brilliantdirectories.com/support/sitemap.xml"
ALLOWED_HOST = "support.brilliantdirectories.com"

ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT / "data"
ARTICLES_DIR = DATA_DIR / "knowledge_articles"
MANIFEST_PATH = DATA_DIR / "knowledge_manifest.json"

HEADERS = {
    "User-Agent": "KnowledgeBrainBot/1.0 (polite public help-center indexing)"
}

REQUEST_TIMEOUT = 25
REQUEST_DELAY_SECONDS = 0.5


def create_session():
    session = requests.Session()
    session.headers.update(HEADERS)

    retry_policy = Retry(
        total=4,
        connect=4,
        read=2,
        status=3,
        backoff_factor=1.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=True,
    )

    adapter = HTTPAdapter(max_retries=retry_policy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


SESSION = create_session()


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def load_manifest():
    if not MANIFEST_PATH.exists():
        return {"pages": {}, "removed_pages": {}}

    try:
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise RuntimeError(
            f"Could not read manifest: {MANIFEST_PATH}"
        ) from exc


def save_manifest(manifest):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = MANIFEST_PATH.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temp_path.replace(MANIFEST_PATH)


def valid_article_url(url):
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname == ALLOWED_HOST
        and parsed.path.startswith("/support/")
        and not parsed.path.lower().endswith(".xml")
    )


def fetch_xml(url):
    response = SESSION.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return ET.fromstring(response.content)


def fetch_sitemap():
    root = fetch_xml(SITEMAP_URL)
    namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    entries = {}

    # Queue supports sitemap indexes, including nested sitemap indexes.
    pending_sitemaps = [SITEMAP_URL]
    visited_sitemaps = set()

    while pending_sitemaps:
        sitemap_url = pending_sitemaps.pop()

        if sitemap_url in visited_sitemaps:
            continue
        visited_sitemaps.add(sitemap_url)

        sitemap_root = root if sitemap_url == SITEMAP_URL else fetch_xml(
            sitemap_url
        )

        if sitemap_root.tag.endswith("sitemapindex"):
            for node in sitemap_root.findall(
                ".//sm:sitemap/sm:loc", namespace
            ):
                child_url = (node.text or "").strip()
                parsed = urlparse(child_url)

                if (
                    parsed.scheme == "https"
                    and parsed.hostname == ALLOWED_HOST
                ):
                    pending_sitemaps.append(child_url)
                elif child_url:
                    print(f"Skipping external sitemap: {child_url}")

        elif sitemap_root.tag.endswith("urlset"):
            for node in sitemap_root.findall("sm:url", namespace):
                loc = (
                    node.findtext(
                        "sm:loc", default="", namespaces=namespace
                    ).strip()
                )
                lastmod = (
                    node.findtext(
                        "sm:lastmod", default="", namespaces=namespace
                    ).strip()
                )

                if loc and valid_article_url(loc):
                    entries[loc] = {"lastmod": lastmod or None}

        time.sleep(REQUEST_DELAY_SECONDS)

    return entries


def extract_article(url):
    response = SESSION.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    for element in soup(
        ["script", "style", "nav", "footer", "header", "form", "noscript"]
    ):
        element.decompose()

    title_element = soup.find("h1") or soup.find("title")
    title = (
        title_element.get_text(" ", strip=True)
        if title_element
        else url
    )

    content = soup.find("article") or soup.find("main") or soup.body or soup
    text = content.get_text("\n", strip=True)

    images = []
    for img in content.find_all("img"):
        src = img.get("src") or img.get("data-src")
        if not src:
            continue

        image_url = urljoin(url, src)
        if urlparse(image_url).scheme in ("http", "https"):
            images.append({
                "url": image_url,
                "alt": (img.get("alt") or "").strip(),
            })

    # Deduplicate image URLs while preserving order.
    unique_images = []
    seen_images = set()
    for image in images:
        if image["url"] not in seen_images:
            seen_images.add(image["url"])
            unique_images.append(image)

    if not text.strip():
        raise ValueError(f"No article text extracted from {url}")

    content_hash = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    return {
        "url": url,
        "title": title,
        "text": text,
        "images": unique_images,
        "content_hash": content_hash,
        "fetched_at": now_utc(),
    }


def article_filename(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest() + ".json"


def write_article(article):
    ARTICLES_DIR.mkdir(parents=True, exist_ok=True)
    path = ARTICLES_DIR / article_filename(article["url"])
    temp_path = path.with_suffix(".tmp")

    temp_path.write_text(
        json.dumps(article, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temp_path.replace(path)


def save_progress(manifest, current, previous, sitemap_urls):
    # Keep previous records for URLs not seen in the sitemap yet.
    # This avoids treating an interrupted crawl as mass deletion.
    combined = {
        url: entry
        for url, entry in previous.items()
        if url not in sitemap_urls
    }
    combined.update(current)
    manifest["pages"] = combined
    save_manifest(manifest)


def crawl():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ARTICLES_DIR.mkdir(parents=True, exist_ok=True)

    manifest = load_manifest()
    previous = manifest.get("pages", {})

    print("Reading sitemap...")
    sitemap_entries = fetch_sitemap()
    sitemap_urls = set(sitemap_entries)

    current = {}
    stats = {
        "discovered": len(sitemap_entries),
        "new": 0,
        "changed": 0,
        "unchanged": 0,
        "failed": 0,
        "removed": 0,
    }

    print(f"Discovered {len(sitemap_entries)} article URLs.")

    for index, (url, metadata) in enumerate(
        sitemap_entries.items(), start=1
    ):
        old = previous.get(url)
        lastmod = metadata["lastmod"]

        # Always retry entries that previously failed.
        # If lastmod is missing, refetch to detect content changes.
        needs_fetch = (
            old is None
            or old.get("status") == "fetch_failed"
            or not old.get("content_hash")
            or lastmod is None
            or old.get("lastmod") != lastmod
        )

        if not needs_fetch:
            current[url] = {
                **old,
                "lastmod": lastmod,
                "status": "unchanged",
            }
            stats["unchanged"] += 1
        else:
            try:
                article = extract_article(url)
                write_article(article)

                if old is None:
                    status = "new"
                    stats["new"] += 1
                elif old.get("content_hash") != article["content_hash"]:
                    status = "changed"
                    stats["changed"] += 1
                else:
                    status = "unchanged"
                    stats["unchanged"] += 1

                current[url] = {
                    "lastmod": lastmod,
                    "content_hash": article["content_hash"],
                    "title": article["title"],
                    "status": status,
                    "article_file": article_filename(url),
                    "last_successful_fetch": article["fetched_at"],
                }

            except (
                requests.RequestException,
                ValueError,
                OSError,
            ) as exc:
                print(
                    f"[{index}/{len(sitemap_entries)}] "
                    f"Failed: {url}: {exc}"
                )
                stats["failed"] += 1

                if old is not None:
                    current[url] = {
                        **old,
                        "lastmod": lastmod,
                        "status": "fetch_failed",
                        "last_error": str(exc),
                    }
                else:
                    current[url] = {
                        "lastmod": lastmod,
                        "status": "fetch_failed",
                        "last_error": str(exc),
                    }

        if index % 25 == 0:
            save_progress(
                manifest, current, previous, sitemap_urls
            )
            print(f"Progress: {index}/{len(sitemap_entries)} URLs")

        time.sleep(REQUEST_DELAY_SECONDS)

    # Only identify removals after the sitemap was read successfully
    # and all its discovered URLs have been considered.
    removed_urls = set(previous) - sitemap_urls
    stats["removed"] = len(removed_urls)

    history = manifest.get("removed_pages", {})
    for url in removed_urls:
        history[url] = {
            "removed_at": now_utc(),
            "previous_entry": previous[url],
        }
        print(f"Removed from sitemap: {url}")

    manifest["pages"] = current
    manifest["removed_pages"] = history
    manifest["last_run_at"] = now_utc()
    manifest["last_run_summary"] = stats
    save_manifest(manifest)

    print("\nCrawl summary:")
    print(json.dumps(stats, indent=2))
    print(f"Manifest: {MANIFEST_PATH}")
    print(f"Article files: {ARTICLES_DIR}")


if __name__ == "__main__":
    crawl()
