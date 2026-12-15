
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


# Configure authentication for tests.
settings.api_key = "test-api-key"

client = TestClient(app)
AUTH_HEADERS = {"X-API-Key": "test-api-key"}


@pytest.fixture
def pending_reply():
    message_id = f"test-approval-{uuid4().hex}"

    response = client.post(
        "/approvals/",
        json={
            "message_id": message_id,
            "draft": (
                "Thank you for contacting us. "
                "We will review your request."
            ),
        },
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    return message_id


def test_create_pending_approval():
    message_id = f"test-create-{uuid4().hex}"

    response = client.post(
        "/approvals/",
        json={
            "message_id": message_id,
            "draft": "This is a test reply.",
        },
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "pending"
    assert data["sent"] is False


def test_approve_reply(pending_reply):
    response = client.post(
        f"/approvals/{pending_reply}/review",
        json={
            "decision": "approve",
            "reviewer": "Test Reviewer",
            "comment": "Approved for testing.",
        },
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "approved"
    assert data["sent"] is False
    assert data["reviewer"] == "Test Reviewer"
    assert data["review_comment"] == "Approved for testing."
    assert data["requires_human_approval"] is True


def test_reject_reply(pending_reply):
    response = client.post(
        f"/approvals/{pending_reply}/review",
        json={
            "decision": "reject",
            "reviewer": "Test Reviewer",
            "comment": "Please revise the draft.",
        },
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "rejected"
    assert data["sent"] is False
    assert data["reviewer"] == "Test Reviewer"
    assert data["review_comment"] == "Please revise the draft."
    assert data["requires_human_approval"] is True


def test_cannot_review_twice(pending_reply):
    first = client.post(
        f"/approvals/{pending_reply}/review",
        json={
            "decision": "approve",
            "reviewer": "Test Reviewer",
        },
        headers=AUTH_HEADERS,
    )

    assert first.status_code == 200

    second = client.post(
        f"/approvals/{pending_reply}/review",
        json={
            "decision": "reject",
            "reviewer": "Test Reviewer",
        },
        headers=AUTH_HEADERS,
    )

    assert second.status_code == 409


def test_nonexistent_reply_returns_404():
    response = client.get(
        "/approvals/nonexistent-message-999",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 404


def test_missing_api_key_returns_401():
    response = client.get("/approvals/nonexistent-message-999")

    assert response.status_code == 401
