import base64
import io
from urllib.parse import urlparse

import requests
from PIL import Image
from openai import OpenAI

from app.core.config import settings


ALLOWED_IMAGE_HOSTS = {
    "s3.amazonaws.com",
    "www.brilliantdirectories.com",
    "brilliantdirectories.com",
    "support.brilliantdirectories.com",
}

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_DIMENSION = 1600


def _get_client():
    if not settings.openai_api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is missing from application settings."
        )

    return OpenAI(api_key=settings.openai_api_key)


def _validate_image_url(image_url: str) -> None:
    parsed = urlparse(image_url)

    if parsed.scheme != "https":
        raise ValueError("Only HTTPS image URLs are allowed.")

    if parsed.hostname not in ALLOWED_IMAGE_HOSTS:
        raise ValueError(
            f"Image host is not allowed: {parsed.hostname}"
        )


def analyze_screenshot(image_url: str, article_url: str) -> dict:
    """Download and analyze one trusted help-center screenshot."""

    _validate_image_url(image_url)

    response = requests.get(
        image_url,
        timeout=(5, 20),
        headers={"User-Agent": "KnowledgeBrainBot/1.0"},
    )
    response.raise_for_status()

    final_url = response.url or image_url
    _validate_image_url(final_url)

    image_bytes = response.content

    if not image_bytes:
        raise ValueError("Downloaded image is empty.")

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds the 8 MB size limit.")

    with Image.open(io.BytesIO(image_bytes)) as image:
        image.verify()

    with Image.open(io.BytesIO(image_bytes)) as image:
        if image.format not in {"PNG", "JPEG", "WEBP"}:
            raise ValueError(
                f"Unsupported image format: {image.format}"
            )

        image = image.convert("RGB")
        image.thumbnail(
            (MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION)
        )

        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=85)

    encoded_image = base64.b64encode(
        buffer.getvalue()
    ).decode("utf-8")

    client = _get_client()

    result = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0,
        messages=[
            {
                "role": "system",
                "content": (
                    "You analyze screenshots from software help articles. "
                    "Describe only details visibly supported by the image. "
                    "Extract readable UI labels, buttons, settings, values, "
                    "tables, and visible workflow steps. Distinguish "
                    "uncertain or unreadable text. Do not infer hidden "
                    "behavior or invent missing controls. Avoid repeating "
                    "the article text unless the screenshot visibly "
                    "confirms it."
                ),
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"Source help article: {article_url}\n"
                            "Describe the visible interface and useful "
                            "details that could help answer a support "
                            "question. Keep the description concise."
                        ),
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": (
                                "data:image/jpeg;base64,"
                                + encoded_image
                            ),
                            "detail": "high",
                        },
                    },
                ],
            },
        ],
        max_tokens=500,
    )

    insights = (
        result.choices[0].message.content or ""
    ).strip()

    if not insights:
        raise ValueError("Vision model returned empty insights.")

    return {
        "image_url": image_url,
        "source_article": article_url,
        "insights": insights,
        "model": "gpt-4o-mini",
    }
