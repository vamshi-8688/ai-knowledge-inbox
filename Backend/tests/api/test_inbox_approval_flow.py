from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.api.routes import inbox as inbox_route

settings.api_key = "test-api-key"
client = TestClient(app)
HEADERS = {"X-API-Key": "test-api-key"}


class FakeWorkflow:
    def process_email(self, email):
        return {
            "message_id": email.message_id,
            "classification": {
                "category": "support",
                "priority": "medium",
                "summary": "Customer asks for assistance.",
                "requires_human_review": True,
            },
            "sources": [{"filename": "support_policy.txt"}],
            "draft": "Thank you for contacting support.",
            "requires_human_approval": True,
            "sent": False,
        }


def test_processing_email_creates_pending_approval(monkeypatch):
    monkeypatch.setattr(inbox_route, "InboxWorkflow", FakeWorkflow)
    message_id = f"inbox-integration-{uuid4().hex}"

    response = client.post(
        "/inbox/process",
        json={
            "message_id": message_id,
            "sender": "customer@example.com",
            "subject": "Need help",
            "body": "Please help me with my account.",
        },
        headers=HEADERS,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["classification"]["category"] == "support"
    assert data["approval_status"] == "pending"
    assert data["sent"] is False

    approval_response = client.get(
        f"/approvals/{message_id}",
        headers=HEADERS,
    )
    assert approval_response.status_code == 200
    approval = approval_response.json()
    assert approval["status"] == "pending"
    assert approval["category"] == "support"
    assert approval["draft"] == "Thank you for contacting support."


def test_approval_flow_records_review_and_confirmed_send(monkeypatch):
    monkeypatch.setattr(inbox_route, "InboxWorkflow", FakeWorkflow)
    message_id = f"inbox-send-{uuid4().hex}"

    created = client.post(
        "/inbox/process",
        json={
            "message_id": message_id,
            "sender": "customer@example.com",
            "subject": "Account question",
            "body": "I need help with my account.",
        },
        headers=HEADERS,
    )
    assert created.status_code == 200

    reviewed = client.post(
        f"/approvals/{message_id}/review",
        json={
            "decision": "approve",
            "reviewer": "Test Reviewer",
        },
        headers=HEADERS,
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "approved"
    assert reviewed.json()["sent"] is False

    sent = client.post(
        f"/approvals/{message_id}/sent",
        headers=HEADERS,
    )
    assert sent.status_code == 200
    assert sent.json()["sent"] is True
    assert sent.json()["final_reply"] == "Thank you for contacting support."

    status = client.get("/approvals/autonomy", headers=HEADERS)
    assert status.status_code == 200
    support = next(
        item for item in status.json()["categories"]
        if item["category"] == "support"
    )
    assert support["consecutive_unchanged_sent"] >= 1


def test_inbox_processing_requires_api_key():
    response = client.post(
        "/inbox/process",
        json={
            "message_id": f"unauthorized-{uuid4().hex}",
            "sender": "customer@example.com",
            "subject": "Help",
            "body": "I need help.",
        },
    )
    assert response.status_code == 401
