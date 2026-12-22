"""Idempotent starter seed data for orders, products, and knowledge_base."""

import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import KnowledgeArticle, Order, Product

logger = logging.getLogger(__name__)


def seed_sample_data(db: Session) -> dict[str, int]:
    """Insert synthetic sample orders, products, and KB articles if tables are empty."""
    inserted = {"orders": 0, "products": 0, "knowledge_base": 0}

    if db.scalar(select(Order.id).limit(1)) is None:
        orders = [
            Order(
                order_id="1052",
                customer_id="C001",
                customer_email="sara@example.com",
                product_id="P001",
                product_name="X Laptop",
                order_date=date(2026, 11, 30),
                order_status="Processing",
                delivery_status="Shipped",
                expected_delivery=date(2026, 12, 6),
                delivered_at=None,
                tracking_number="TRK-1052-AL",
                notes="Fictional sample order",
            ),
            Order(
                order_id="1053",
                customer_id="C002",
                customer_email="adam@example.com",
                product_id="P003",
                product_name="Wireless Headphones",
                order_date=date(2026, 12, 1),
                order_status="Completed",
                delivery_status="Delivered",
                expected_delivery=date(2026, 12, 3),
                delivered_at=date(2026, 12, 3),
                tracking_number="TRK-1053-AL",
                notes="Fictional sample order",
            ),
            Order(
                order_id="1054",
                customer_id="C003",
                customer_email="lina@example.com",
                product_id="P003",
                product_name="Wireless Headphones",
                order_date=date(2026, 11, 27),
                order_status="Completed",
                delivery_status="Delivered",
                expected_delivery=date(2026, 12, 2),
                delivered_at=date(2026, 12, 2),
                tracking_number="TRK-1054-AL",
                notes="Fictional sample order",
            ),
            Order(
                order_id="1055",
                customer_id="C007",
                customer_email="meriem@example.com",
                product_id="P002",
                product_name="Y Laptop",
                order_date=date(2026, 12, 1),
                order_status="Completed",
                delivery_status="Delivered",
                expected_delivery=date(2026, 12, 3),
                delivered_at=date(2026, 12, 3),
                tracking_number="TRK-1055-AL",
                notes="Fictional sample order",
            ),
        ]
        db.add_all(orders)
        inserted["orders"] = len(orders)

    if db.scalar(select(Product.id).limit(1)) is None:
        products = [
            Product(
                product_id="P001",
                product_name="X Laptop",
                category="Laptop",
                price_dzd=120000,
                specifications="16 GB RAM; 512 GB SSD; 15.6-inch display",
                stock_quantity=5,
                availability="In stock",
                description="Everyday laptop for study and office work.",
            ),
            Product(
                product_id="P002",
                product_name="Y Laptop",
                category="Laptop",
                price_dzd=145000,
                specifications="32 GB RAM; 1 TB SSD; 15.6-inch display",
                stock_quantity=3,
                availability="In stock",
                description="Higher-spec laptop for demanding workloads.",
            ),
            Product(
                product_id="P003",
                product_name="Wireless Headphones",
                category="Accessories",
                price_dzd=8000,
                specifications="Bluetooth; wireless; built-in microphone",
                stock_quantity=12,
                availability="In stock",
                description="Wireless headphones for calls and everyday listening.",
            ),
            Product(
                product_id="P004",
                product_name="USB-C Hub",
                category="Accessories",
                price_dzd=6500,
                specifications="6 ports; USB-C connection; HDMI output",
                stock_quantity=0,
                availability="Out of stock",
                description="Multi-port adapter for compatible laptops.",
            ),
        ]
        db.add_all(products)
        inserted["products"] = len(products)

    if db.scalar(select(KnowledgeArticle.id).limit(1)) is None:
        articles = [
            KnowledgeArticle(
                article_id="K001",
                category="FAQ",
                topic="Working hours",
                question_or_problem="What are your working hours?",
                keywords="hours; opening; Saturday; schedule",
                answer_or_steps="Customer support is available Monday to Saturday, 9:00 AM to 5:00 PM.",
                escalation_condition="Escalate if the customer asks about an exception not covered here.",
                active=True,
            ),
            KnowledgeArticle(
                article_id="K002",
                category="Return Policy",
                topic="Return window",
                question_or_problem="Can I return a product?",
                keywords="return; exchange; refund; send back",
                answer_or_steps=(
                    "Returns can be requested within 14 days of delivery, subject to "
                    "product condition and approval. The support team must review the "
                    "order before confirming eligibility."
                ),
                escalation_condition="Always require human review before approving a return or refund.",
                active=True,
            ),
            KnowledgeArticle(
                article_id="K003",
                category="Technical Support",
                topic="Login issue",
                question_or_problem="Customer cannot log into their account.",
                keywords="login; sign in; password; account access",
                answer_or_steps=(
                    "Ask the customer to check the email address, confirm the password, "
                    "and use the password-reset option. If the problem continues, collect "
                    "the error message and escalate to technical support."
                ),
                escalation_condition=(
                    "Escalate if password reset does not solve the issue or an "
                    "account-security concern is reported."
                ),
                active=True,
            ),
            KnowledgeArticle(
                article_id="K004",
                category="Delivery Policy",
                topic="Delayed delivery",
                question_or_problem="What should happen when an order is delayed?",
                keywords="late; delayed; tracking; delivery",
                answer_or_steps=(
                    "Check the latest delivery status and expected delivery date in the "
                    "Orders table. Do not promise a new delivery date unless it is "
                    "present in the order data."
                ),
                escalation_condition=(
                    "Escalate when tracking is unavailable, the expected date has "
                    "passed, or the order appears lost."
                ),
                active=True,
            ),
            KnowledgeArticle(
                article_id="K005",
                category="Payment Policy",
                topic="Payment problem",
                question_or_problem="What should happen when a customer reports a payment problem?",
                keywords="payment; charged; duplicate; transaction",
                answer_or_steps=(
                    "Acknowledge the concern and ask for the order or transaction "
                    "reference if missing. Payment status must be verified by an "
                    "authorized employee or payment system."
                ),
                escalation_condition=(
                    "Always escalate payment disputes. Never claim a refund or payment "
                    "correction has been completed without verification."
                ),
                active=True,
            ),
            KnowledgeArticle(
                article_id="K006",
                category="Product Information",
                topic="Product availability",
                question_or_problem="How should product availability be answered?",
                keywords="stock; available; in stock; price; specifications",
                answer_or_steps=(
                    "Use the current Product Catalog values for price, specifications "
                    "and stock. If a product is not listed, say that the information "
                    "needs confirmation."
                ),
                escalation_condition="Escalate if product information is missing or inconsistent.",
                active=True,
            ),
        ]
        db.add_all(articles)
        inserted["knowledge_base"] = len(articles)

    if any(inserted.values()):
        db.commit()
    return inserted


def seed_on_startup() -> None:
    """Safely seed sample data at app startup when tables exist and are empty."""
    db = SessionLocal()
    try:
        counts = seed_sample_data(db)
        if any(counts.values()):
            logger.info("Seeded starter database rows: %s", counts)
    except SQLAlchemyError as exc:
        logger.debug("Skipping startup seed (tables may not be migrated yet): %s", exc)
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    session = SessionLocal()
    try:
        result = seed_sample_data(session)
        print(f"Seed complete: {result}")
    finally:
        session.close()
