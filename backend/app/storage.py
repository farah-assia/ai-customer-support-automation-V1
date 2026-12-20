"""PostgreSQL persistence helpers using SQLAlchemy 2.0 sessions."""

from typing import Optional

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .models import Ticket, utc_now
from .schemas import TicketCreate, TicketReview, TicketUpdate


def check_database_connection(db: Session) -> None:
    """Run a lightweight query to confirm PostgreSQL is reachable."""
    db.execute(text("SELECT 1"))


def create_ticket(db: Session, payload: TicketCreate) -> Ticket:
    """Insert a new ticket row into PostgreSQL and return the saved model."""
    ticket = Ticket(
        customer_id=payload.customer_id,
        customer_name=payload.customer_name,
        customer_email=payload.customer_email,
        message=payload.message,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


def list_tickets(
    db: Session,
    processing_status: Optional[str] = None,
    review_status: Optional[str] = None,
) -> list[Ticket]:
    """Retrieve tickets ordered by ID, with optional status filters."""
    stmt = select(Ticket)
    if processing_status is not None:
        stmt = stmt.where(Ticket.processing_status == processing_status)
    if review_status is not None:
        stmt = stmt.where(Ticket.review_status == review_status)
    stmt = stmt.order_by(Ticket.id.asc())
    return list(db.scalars(stmt).all())


def get_ticket(db: Session, ticket_id: int) -> Optional[Ticket]:
    """Retrieve one ticket by primary key ID, or None if missing."""
    return db.get(Ticket, ticket_id)


def update_ticket(
    db: Session, ticket_id: int, payload: TicketUpdate
) -> Optional[Ticket]:
    """Apply partial PATCH updates to an existing ticket row."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        return None

    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(ticket, field, value)
    ticket.updated_at = utc_now()

    db.commit()
    db.refresh(ticket)
    return ticket


def review_ticket(
    db: Session, ticket_id: int, payload: TicketReview
) -> Optional[Ticket]:
    """Record a human agent's review decision and finalize the ticket."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        return None

    now = utc_now()
    if payload.final_reply is not None:
        ticket.final_reply = payload.final_reply
    elif ticket.final_reply is None and ticket.suggested_reply is not None:
        ticket.final_reply = ticket.suggested_reply

    ticket.reviewed_by = payload.reviewed_by
    ticket.reviewed_at = now
    ticket.review_status = payload.review_status
    ticket.human_review = False
    ticket.updated_at = now

    if payload.review_status == "Rejected":
        ticket.processing_status = "Needs Manual Handling"
    else:
        ticket.processing_status = "Completed"
        ticket.resolved_at = now
        if payload.mark_as_sent:
            ticket.sent_by = payload.reviewed_by
            ticket.sent_at = now

    db.commit()
    db.refresh(ticket)
    return ticket
