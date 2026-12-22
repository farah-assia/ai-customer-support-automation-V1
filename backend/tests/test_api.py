"""Unit/integration tests for ticket CRUD, direct Gemini triage, and human review."""

import os
import unittest
from unittest.mock import patch

# Provide an in-memory SQLite URL before importing app.main so tests run offline
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["GEMINI_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.ai_service import AIConfigurationError, AIServiceError  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas import TicketUpdate  # noqa: E402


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
        self.assertEqual(body["ai_provider"], "gemini")
        self.assertFalse(body["ai_configured"])

    @patch("app.main.analyze_ticket_message")
    def test_create_auto_analyzes_filters_and_reviews(self, mock_analyze) -> None:
        mock_analyze.return_value = TicketUpdate(
            category="Order Inquiry",
            intent="Check delivery status",
            urgency="Medium",
            summary="Customer asks for the status of order #1052.",
            extracted_entities={"order_number": "1052"},
            recommended_action="Check order #1052 in Orders and verify tracking.",
            suggested_reply="Hello Sara Benali, let me check order #1052 for you.",
            final_reply="Hello Sara Benali, let me check order #1052 for you.",
            processing_status="Pending Human Review",
            human_review=True,
            review_status="Pending Review",
        )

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
        self.assertEqual(created["category"], "Order Inquiry")
        self.assertEqual(created["extracted_entities"], {"order_number": "1052"})
        self.assertEqual(created["processing_status"], "Pending Human Review")
        mock_analyze.assert_called_once()
        call_args = mock_analyze.call_args
        self.assertEqual(call_args.args, ("Sara Benali", "Where is my order #1052?"))
        self.assertEqual(call_args.kwargs["customer_id"], "C001")
        self.assertEqual(len(call_args.kwargs["tools"]), 8)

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

    @patch("app.main.analyze_ticket_message")
    def test_create_still_saves_when_gemini_unconfigured_and_analyze_retries(
        self, mock_analyze
    ) -> None:
        mock_analyze.side_effect = AIConfigurationError("GEMINI_API_KEY is missing")

        create_res = self.client.post(
            "/tickets",
            json={
                "customer_id": "C002",
                "customer_name": "Adam Karim",
                "customer_email": "adam@example.com",
                "message": "Does the X Laptop have 16 GB RAM?",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        created = create_res.json()
        self.assertEqual(created["processing_status"], "New")
        self.assertIsNone(created["category"])

        # Explicit /analyze returns 503 while unconfigured
        fail_res = self.client.post("/tickets/1/analyze")
        self.assertEqual(fail_res.status_code, 503)

        # Explicit /analyze returns 502 on Gemini upstream error
        mock_analyze.side_effect = AIServiceError("Gemini quota exceeded")
        gateway_res = self.client.post("/tickets/1/analyze")
        self.assertEqual(gateway_res.status_code, 502)

        # Explicit /analyze succeeds once Gemini is available
        mock_analyze.side_effect = None
        mock_analyze.return_value = TicketUpdate(
            category="Product Inquiry",
            intent="Ask product specs",
            urgency="Low",
            summary="Customer asks about X Laptop RAM.",
            extracted_entities={"product_name": "X Laptop"},
            recommended_action="Verify specs in Product Catalog.",
            suggested_reply="Hello Adam Karim, we will confirm the X Laptop specs shortly.",
            final_reply="Hello Adam Karim, we will confirm the X Laptop specs shortly.",
            processing_status="Pending Human Review",
            human_review=True,
            review_status="Pending Review",
        )
        ok_res = self.client.post("/tickets/1/analyze")
        self.assertEqual(ok_res.status_code, 200)
        self.assertEqual(ok_res.json()["category"], "Product Inquiry")

    def test_missing_ticket_returns_404(self) -> None:
        self.assertEqual(self.client.get("/tickets/999").status_code, 404)
        self.assertEqual(
            self.client.patch("/tickets/999", json={"urgency": "Low"}).status_code,
            404,
        )
        self.assertEqual(self.client.post("/tickets/999/analyze").status_code, 404)
        self.assertEqual(
            self.client.post(
                "/tickets/999/review",
                json={"reviewed_by": "agent", "review_status": "Approved"},
            ).status_code,
            404,
        )


if __name__ == "__main__":
    unittest.main()
