from io import BytesIO

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


settings.api_key = "test-api-key"

client = TestClient(app)
AUTH_HEADERS = {"X-API-Key": "test-api-key"}


def test_upload_without_api_key_returns_401():
    response = client.post(
        "/documents/upload",
        files={"file": ("sample.txt", BytesIO(b"Hello world"), "text/plain")},
    )

    assert response.status_code == 401


def test_upload_with_invalid_api_key_returns_401():
    response = client.post(
        "/documents/upload",
        headers={"X-API-Key": "wrong-key"},
        files={"file": ("sample.txt", BytesIO(b"Hello world"), "text/plain")},
    )

    assert response.status_code == 401


def test_upload_rejects_unsupported_file_type():
    response = client.post(
        "/documents/upload",
        headers=AUTH_HEADERS,
        files={"file": ("sample.exe", BytesIO(b"test"), "application/octet-stream")},
    )

    assert response.status_code == 400
    
    
def test_upload_rejects_oversized_file():
    max_bytes = settings.max_file_size_mb * 1024 * 1024
    content = b"a" * (max_bytes + 1)

    response = client.post(
        "/documents/upload",
        headers=AUTH_HEADERS,
        files={
            "file": (
                "large.txt",
                BytesIO(content),
                "text/plain",
            )
        },
    )

    assert response.status_code == 413


def test_upload_rejects_empty_file():
    response = client.post(
        "/documents/upload",
        headers=AUTH_HEADERS,
        files={
            "file": (
                "empty.txt",
                BytesIO(b""),
                "text/plain",
            )
        },
    )

    assert response.status_code == 400