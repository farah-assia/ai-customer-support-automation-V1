"""Unit tests verifying the two-phase Gemini tool-calling loop in ai_service.py."""

import os
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["GEMINI_API_KEY"] = "test-key"

from google.genai import types  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.ai_service import (  # noqa: E402
    ExtractedEntities,
    TicketAIResult,
    analyze_ticket_message,
)
from app.database import Base  # noqa: E402
from app.seed import seed_sample_data  # noqa: E402
from app.tools import build_support_tools  # noqa: E402


class _FakeModels:
    """Simulates multi-round Gemini tool calling followed by structured output."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def generate_content(self, model: str, contents, config: types.GenerateContentConfig):
        self.calls.append({"model": model, "contents": contents, "config": config})
        step = len(self.calls)

        # Round 1: Gemini chooses get_customer_orders()
        if step == 1:
            fc = SimpleNamespace(name="get_customer_orders", args={})
            model_content = types.Content(
                role="model",
                parts=[types.Part.from_function_call(name="get_customer_orders", args={})],
            )
            return SimpleNamespace(
                function_calls=[fc],
                candidates=[SimpleNamespace(content=model_content)],
                text=None,
            )

        # Round 2: Gemini chooses check_return_eligibility("1054") and get_return_policy()
        if step == 2:
            fc1 = SimpleNamespace(
                name="check_return_eligibility", args={"order_number": "1054"}
            )
            fc2 = SimpleNamespace(name="get_return_policy", args={})
            model_content = types.Content(
                role="model",
                parts=[
                    types.Part.from_function_call(
                        name="check_return_eligibility", args={"order_number": "1054"}
                    ),
                    types.Part.from_function_call(name="get_return_policy", args={}),
                ],
            )
            return SimpleNamespace(
                function_calls=[fc1, fc2],
                candidates=[SimpleNamespace(content=model_content)],
                text=None,
            )

        # Round 3: Gemini finishes Phase 1 tool loop with grounded notes
        if step == 3:
            return SimpleNamespace(
                function_calls=[],
                candidates=[],
                text="Order #1054 was delivered 8 days ago and is within the 14-day return window.",
            )

        # Round 4 (Phase 2): Gemini formats structured JSON using collected facts
        parsed = TicketAIResult(
            categories=["Return/Refund"],
            intent="Request return for delivered Wireless Headphones",
            urgency="Medium",
            summary="Lina Haddad wants to return Wireless Headphones from order #1054.",
            entities=ExtractedEntities(
                order_number="1054",
                product_name="Wireless Headphones",
                tracking_number="TRK-1054-AL",
                issue_type="Return request",
            ),
            recommended_action="Review eligibility for order #1054 under K002.",
            suggested_reply=(
                "Hello Lina Haddad, your order #1054 (Wireless Headphones) was delivered "
                "on 2026-12-02 and is within our 14-day return window. Our team will review "
                "your request shortly."
            ),
        )
        return SimpleNamespace(function_calls=[], parsed=parsed, text=None)


class AIServiceToolLoopTestCase(unittest.TestCase):
    """Verifies tool dispatch, role='user' responses, and final structured output."""

    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        Base.metadata.create_all(bind=self.engine)
        self.db = SessionLocal()
        seed_sample_data(self.db)

    def tearDown(self) -> None:
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    @patch("app.ai_service.genai.Client")
    def test_tool_loop_executes_real_db_tools_and_returns_structured_update(
        self, mock_client_cls
    ) -> None:
        fake_models = _FakeModels()
        mock_client_cls.return_value = SimpleNamespace(models=fake_models)

        tools = build_support_tools(
            self.db,
            customer_id="C003",
            reference_date=date(2026, 12, 10),
        )
        update = analyze_ticket_message(
            customer_name="Lina Haddad",
            message="I want to return the headphones I bought last week.",
            tools=tools,
            customer_id="C003",
        )

        # 3 Phase-1 tool-loop calls + 1 Phase-2 structured JSON call
        self.assertEqual(len(fake_models.calls), 4)

        # Verify Round 2 received the real get_customer_orders result in role='user'
        round2_contents = fake_models.calls[1]["contents"]
        tool_turn_round1 = round2_contents[2]
        self.assertEqual(tool_turn_round1.role, "user")
        self.assertEqual(
            tool_turn_round1.parts[0].function_response.response["result"]["orders"][0]["order_id"],
            "1054",
        )

        # Verify Round 3 received eligibility (8 days) + return policy (14 days)
        round3_contents = fake_models.calls[2]["contents"]
        tool_turn_round2 = round3_contents[4]
        self.assertEqual(tool_turn_round2.role, "user")
        elig_resp = tool_turn_round2.parts[0].function_response.response["result"]
        policy_resp = tool_turn_round2.parts[1].function_response.response["result"]
        self.assertTrue(elig_resp["within_return_window"])
        self.assertEqual(elig_resp["days_since_delivery"], 8)
        self.assertEqual(policy_resp["return_window_days"], 14)

        # Verify Phase 2 prompt included collected facts and no tools
        phase2_call = fake_models.calls[3]
        self.assertIsNone(phase2_call["config"].tools)
        self.assertIn("TRK-1054-AL", phase2_call["contents"])

        # Verify final TicketUpdate values
        self.assertEqual(update.category, "Return/Refund")
        self.assertEqual(
            update.extracted_entities,
            {
                "order_number": "1054",
                "product_name": "Wireless Headphones",
                "tracking_number": "TRK-1054-AL",
                "issue_type": "Return request",
            },
        )
        self.assertIn("1054", update.suggested_reply)
        self.assertEqual(update.processing_status, "Pending Human Review")


if __name__ == "__main__":
    unittest.main()
