"""PostgreSQL-backed Gemini function-calling tools for customer support."""

import re
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import KnowledgeArticle, Order, Product, Ticket

RETURN_WINDOW_DAYS = 14


def _serialize_order(order: Order) -> dict[str, Any]:
    """Convert an Order ORM row into a JSON-friendly dictionary."""
    return {
        "order_id": order.order_id,
        "customer_id": order.customer_id,
        "product_id": order.product_id,
        "product_name": order.product_name,
        "order_date": order.order_date.isoformat() if order.order_date else None,
        "order_status": order.order_status,
        "delivery_status": order.delivery_status,
        "expected_delivery": (
            order.expected_delivery.isoformat() if order.expected_delivery else None
        ),
        "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
        "tracking_number": order.tracking_number,
    }


def _find_product(
    db: Session, product_name: str
) -> tuple[Optional[Product], Optional[dict[str, Any]]]:
    """Match a product row by exact name or unique partial match."""
    query = " ".join(str(product_name).lower().split())
    if not query:
        return None, {"found": False, "message": "Product name is empty."}

    products = list(db.scalars(select(Product).order_by(Product.id.asc())).all())
    exact = [p for p in products if p.product_name.lower() == query]
    if len(exact) == 1:
        return exact[0], None

    partial = [
        p
        for p in products
        if query in p.product_name.lower() or p.product_name.lower() in query
    ]
    if len(partial) == 1:
        return partial[0], None
    if len(partial) > 1:
        return None, {
            "found": False,
            "ambiguous": True,
            "matches": [p.product_name for p in partial],
            "message": "Multiple products matched; ask the customer which product they mean.",
        }

    return None, {
        "found": False,
        "product_name": product_name,
        "message": "Product not found in catalog.",
    }


def _find_customer_order(
    db: Session, order_number: str, customer_id: str
) -> tuple[Optional[Order], Optional[dict[str, Any]]]:
    """Fetch one order and verify ownership against the active customer ID."""
    normalized = str(order_number).strip().lstrip("#")
    order = db.scalar(select(Order).where(Order.order_id == normalized))
    if order is None:
        return None, {
            "found": False,
            "order_number": normalized,
            "message": f"No order found with number {normalized}.",
        }
    if order.customer_id.strip().upper() != customer_id:
        return None, {
            "found": False,
            "order_number": normalized,
            "message": "Order does not belong to the current customer.",
        }
    return order, None


def _score_article(article: KnowledgeArticle, query_tokens: set[str], query_text: str) -> int:
    """Score an active knowledge base article against a natural-language query."""
    score = 0
    keywords = [
        k.strip().lower()
        for k in re.split(r"[;,]", article.keywords)
        if k.strip()
    ]
    for kw in keywords:
        if kw in query_text:
            score += 3
        elif any(tok in kw for tok in query_tokens):
            score += 1

    searchable = " ".join(
        [article.category, article.topic, article.question_or_problem]
    ).lower()
    for tok in query_tokens:
        if tok in searchable:
            score += 1
    return score


def build_support_tools(
    db: Session,
    customer_id: str,
    current_ticket_id: Optional[int] = None,
    reference_date: Optional[date] = None,
) -> list[Callable[..., dict[str, Any]]]:
    """Build Gemini tool functions bound to the active DB session and customer context."""
    active_customer_id = customer_id.strip().upper()

    def get_order_status(order_number: str) -> dict[str, Any]:
        """Look up order status, delivery status, and tracking number for one order.

        Args:
            order_number: Order ID such as "1052" or "#1052".
        """
        order, err = _find_customer_order(db, order_number, active_customer_id)
        if err:
            return err
        assert order is not None
        return {"found": True, **_serialize_order(order)}

    def get_product_details(product_name: str) -> dict[str, Any]:
        """Retrieve a product's description, specifications, price (DZD), and category.

        Args:
            product_name: Name of the product, such as "X Laptop" or "Wireless Headphones".
        """
        product, err = _find_product(db, product_name)
        if err:
            return err
        assert product is not None
        return {
            "found": True,
            "product_id": product.product_id,
            "product_name": product.product_name,
            "category": product.category,
            "price_dzd": product.price_dzd,
            "specifications": product.specifications,
            "description": product.description,
        }

    def check_product_stock(product_name: str) -> dict[str, Any]:
        """Check current stock quantity and availability status for a product.

        Args:
            product_name: Name of the product, such as "X Laptop" or "USB-C Hub".
        """
        product, err = _find_product(db, product_name)
        if err:
            return err
        assert product is not None
        return {
            "found": True,
            "product_id": product.product_id,
            "product_name": product.product_name,
            "stock_quantity": product.stock_quantity,
            "availability": product.availability,
        }

    def get_return_policy() -> dict[str, Any]:
        """Retrieve the company's official return and refund policy."""
        article = db.scalar(
            select(KnowledgeArticle).where(
                KnowledgeArticle.active.is_(True),
                KnowledgeArticle.article_id == "K002",
            )
        )
        if article is None:
            article = db.scalar(
                select(KnowledgeArticle).where(
                    KnowledgeArticle.active.is_(True),
                    KnowledgeArticle.category == "Return Policy",
                )
            )
        if article is None:
            return {
                "found": False,
                "return_window_days": RETURN_WINDOW_DAYS,
                "requires_human_review": True,
                "message": "Return policy article not found; escalate to human review.",
            }
        return {
            "found": True,
            "article_id": article.article_id,
            "topic": article.topic,
            "return_window_days": RETURN_WINDOW_DAYS,
            "policy_summary": article.answer_or_steps,
            "requires_human_review": True,
            "escalation_condition": article.escalation_condition,
        }

    def search_knowledge_base(query: str) -> dict[str, Any]:
        """Search FAQs, delivery/payment policies, and technical troubleshooting articles.

        Args:
            query: Keywords or short question describing the customer's topic.
        """
        query_text = str(query).lower().strip()
        tokens = {t for t in re.findall(r"[a-z0-9-]+", query_text) if len(t) >= 3}
        if not tokens:
            return {"match_count": 0, "articles": []}

        articles = list(
            db.scalars(
                select(KnowledgeArticle).where(KnowledgeArticle.active.is_(True))
            ).all()
        )
        scored: list[tuple[int, KnowledgeArticle]] = []
        for article in articles:
            score = _score_article(article, tokens, query_text)
            if score > 0:
                scored.append((score, article))

        scored.sort(key=lambda pair: (-pair[0], pair[1].article_id))
        top_matches = [
            {
                "article_id": art.article_id,
                "category": art.category,
                "topic": art.topic,
                "answer_or_steps": art.answer_or_steps,
                "escalation_condition": art.escalation_condition,
            }
            for _, art in scored[:3]
        ]
        return {"match_count": len(top_matches), "articles": top_matches}

    def get_customer_orders() -> dict[str, Any]:
        """Retrieve all orders belonging to the currently active customer."""
        orders = list(
            db.scalars(
                select(Order)
                .where(Order.customer_id == active_customer_id)
                .order_by(Order.order_id.asc())
            ).all()
        )
        return {
            "customer_id": active_customer_id,
            "order_count": len(orders),
            "orders": [_serialize_order(o) for o in orders],
        }

    def get_customer_previous_tickets() -> dict[str, Any]:
        """Retrieve recent previous support tickets for the currently active customer."""
        stmt = select(Ticket).where(Ticket.customer_id == active_customer_id)
        if current_ticket_id is not None:
            stmt = stmt.where(Ticket.id != current_ticket_id)
        stmt = stmt.order_by(Ticket.id.desc()).limit(5)

        tickets = list(db.scalars(stmt).all())
        return {
            "customer_id": active_customer_id,
            "previous_ticket_count": len(tickets),
            "tickets": [
                {
                    "ticket_id": t.id,
                    "message": t.message,
                    "category": t.category,
                    "processing_status": t.processing_status,
                    "review_status": t.review_status,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t in tickets
            ],
        }

    def check_return_eligibility(order_number: str) -> dict[str, Any]:
        """Check whether an order is within the 14-day return window from delivery.

        Args:
            order_number: Order ID such as "1054" or "#1054".
        """
        order, err = _find_customer_order(db, order_number, active_customer_id)
        if err:
            return err
        assert order is not None

        if order.delivered_at is None:
            return {
                "found": True,
                "order_id": order.order_id,
                "delivered": False,
                "eligible_for_review": False,
                "requires_human_review": True,
                "reason": "Order has not been marked as delivered yet.",
            }

        today = reference_date or datetime.now(timezone.utc).date()
        days_since = (today - order.delivered_at).days
        within_window = 0 <= days_since <= RETURN_WINDOW_DAYS

        return {
            "found": True,
            "order_id": order.order_id,
            "product_name": order.product_name,
            "delivered": True,
            "delivered_at": order.delivered_at.isoformat(),
            "checked_on": today.isoformat(),
            "days_since_delivery": days_since,
            "return_window_days": RETURN_WINDOW_DAYS,
            "within_return_window": within_window,
            "eligible_for_review": within_window,
            "requires_human_review": True,
        }

    return [
        get_order_status,
        get_product_details,
        check_product_stock,
        get_return_policy,
        search_knowledge_base,
        get_customer_orders,
        get_customer_previous_tickets,
        check_return_eligibility,
    ]
