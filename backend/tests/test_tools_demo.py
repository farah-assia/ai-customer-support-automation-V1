"""Offline unit tests for all 8 SQLAlchemy-backed customer-support tools."""

import os
import unittest
from datetime import date

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import Base  # noqa: E402
from app.models import Ticket  # noqa: E402
from app.seed import seed_sample_data  # noqa: E402
from app.tools import build_support_tools  # noqa: E402


class SupportToolsTestCase(unittest.TestCase):
    """Tests all 8 tools against an isolated seeded SQLite database."""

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

    def _tool_map(self, customer_id: str, **kwargs):
        tools = build_support_tools(self.db, customer_id=customer_id, **kwargs)
        return {fn.__name__: fn for fn in tools}

    def test_order_status_and_customer_privacy(self) -> None:
        tools = self._tool_map("C001")
        own = tools["get_order_status"]("#1052")
        self.assertTrue(own["found"])
        self.assertEqual(own["product_name"], "X Laptop")
        self.assertEqual(own["delivery_status"], "Shipped")

        # Order 1053 belongs to C002, so C001 cannot read it
        other = tools["get_order_status"]("1053")
        self.assertFalse(other["found"])

    def test_product_details_and_stock(self) -> None:
        tools = self._tool_map("C001")
        details = tools["get_product_details"]("x laptop")
        self.assertTrue(details["found"])
        self.assertEqual(details["price_dzd"], 120000)

        stock = tools["check_product_stock"]("USB-C Hub")
        self.assertTrue(stock["found"])
        self.assertEqual(stock["stock_quantity"], 0)
        self.assertEqual(stock["availability"], "Out of stock")

        ambiguous = tools["get_product_details"]("Laptop")
        self.assertFalse(ambiguous["found"])
        self.assertTrue(ambiguous["ambiguous"])

    def test_return_policy_and_kb_search(self) -> None:
        tools = self._tool_map("C001")
        policy = tools["get_return_policy"]()
        self.assertTrue(policy["found"])
        self.assertEqual(policy["return_window_days"], 14)
        self.assertTrue(policy["requires_human_review"])

        tech = tools["search_knowledge_base"]("I cannot login after resetting password")
        self.assertGreaterEqual(tech["match_count"], 1)
        self.assertEqual(tech["articles"][0]["article_id"], "K003")

        hours = tools["search_knowledge_base"]("working hours on Saturday")
        self.assertEqual(hours["articles"][0]["article_id"], "K001")

    def test_customer_orders_and_previous_tickets(self) -> None:
        t1 = Ticket(
            customer_id="C001",
            customer_name="Sara Benali",
            customer_email="sara@example.com",
            message="Where is my order #1052?",
            category="Order Inquiry",
        )
        t2 = Ticket(
            customer_id="C001",
            customer_name="Sara Benali",
            customer_email="sara@example.com",
            message="The tracking page has not changed.",
        )
        self.db.add_all([t1, t2])
        self.db.commit()
        self.db.refresh(t1)
        self.db.refresh(t2)

        tools = self._tool_map("C001", current_ticket_id=t2.id)
        orders_res = tools["get_customer_orders"]()
        self.assertEqual(orders_res["order_count"], 1)
        self.assertEqual(orders_res["orders"][0]["order_id"], "1052")

        prev_res = tools["get_customer_previous_tickets"]()
        self.assertEqual(prev_res["previous_ticket_count"], 1)
        self.assertEqual(prev_res["tickets"][0]["ticket_id"], t1.id)

    def test_check_return_eligibility_date_math(self) -> None:
        # Order 1054 (C003) was delivered on 2026-12-02
        within = self._tool_map("C003", reference_date=date(2026, 12, 10))
        res_ok = within["check_return_eligibility"]("1054")
        self.assertTrue(res_ok["within_return_window"])
        self.assertEqual(res_ok["days_since_delivery"], 8)

        expired = self._tool_map("C003", reference_date=date(2026, 12, 30))
        res_late = expired["check_return_eligibility"]("1054")
        self.assertFalse(res_late["within_return_window"])
        self.assertEqual(res_late["days_since_delivery"], 28)

        # Order 1052 (C001) has not been delivered yet
        undelivered = self._tool_map("C001", reference_date=date(2026, 12, 10))
        res_un = undelivered["check_return_eligibility"]("1052")
        self.assertFalse(res_un["delivered"])
        self.assertFalse(res_un["eligible_for_review"])


if __name__ == "__main__":
    unittest.main()
