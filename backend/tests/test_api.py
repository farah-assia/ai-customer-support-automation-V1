"""Unit/integration tests for ticket CRUD, filtering, and human review flows."""

import os
import unittest
from unittest.mock import patch

# Provide an in-memory SQLite URL before importing app.main so import never requires Postgres
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["N8N_WEBHOOK_URL"] = ""

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


class TicketApiTestCase(unittest.TestCase):
    """Tests all endpoints against an isolated in-memory SQLite database."""

    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.TestingSessionLocal = sessionmaker(
            bind=self.engine, autoflush=False, autocommit=False
        )
        Base.metadata.create_all(bind=self.engine)

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_health_endpoint(self) -> None:
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["database"], "connected")

    @patch("app.main.notify_n8n_new_ticket")
    def test_create_patch_filter_and_review_lifecycle(self, mock_notify) -> None:
        create_res = self.client.post(
            "/tickets",
            json={
                "customer_id": "C001",
                "customer_name": "Sara Benali",
                "customer_email": "sara@example.com",
                "message": "Where is my order #1052?",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        created = create_res.json()
        self.assertEqual(created["id"], 1)
        self.assertEqual(created["processing_status"], "New")
        mock_notify.assert_called_once()

        # Simulate n8n updating AI triage results
        patch_res = self.client.patch(
            "/tickets/1",
            json={
                "category": "Order Inquiry",
                "intent": "Check delivery status",
                "urgency": "Medium",
                "extracted_entities": {"order_number": "1052"},
                "suggested_reply": "Hello Sara Benali, your order #1052 is Shipped.",
                "final_reply": "Hello Sara Benali, your order #1052 is Shipped.",
                "processing_status": "Pending Human Review",
                "human_review": True,
                "review_status": "Pending Review",
            },
        )
        self.assertEqual(patch_res.status_code, 200)
        patched = patch_res.json()
        self.assertEqual(patched["category"], "Order Inquiry")
        self.assertEqual(patched["extracted_entities"], {"order_number": "1052"})

        # Filter by processing_status
        filtered = self.client.get(
            "/tickets", params={"processing_status": "Pending Human Review"}
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(len(filtered.json()), 1)

        # Human agent approves and sends reply
        review_res = self.client.post(
            "/tickets/1/review",
            json={
                "reviewed_by": "agent_amina",
                "review_status": "Approved",
                "mark_as_sent": True,
            },
        )
        self.assertEqual(review_res.status_code, 200)
        reviewed = review_res.json()
        self.assertEqual(reviewed["processing_status"], "Completed")
        self.assertFalse(reviewed["human_review"])
        self.assertEqual(reviewed["sent_by"], "agent_amina")
        self.assertIsNotNone(reviewed["resolved_at"])

    def test_missing_ticket_returns_404(self) -> None:
        self.assertEqual(self.client.get("/tickets/999").status_code, 404)
        self.assertEqual(
            self.client.patch("/tickets/999", json={"urgency": "Low"}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                "/tickets/999/review",
                json={"reviewed_by": "agent", "review_status": "Approved"},
            ).status_code,
            404,
        )


if __name__ == "__main__":
    unittest.main()
