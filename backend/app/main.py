"""FastAPI application entrypoint using PostgreSQL and Gemini tool-calling."""

from contextlib import asynccontextmanager
import logging
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import storage
from .ai_service import AIConfigurationError, AIServiceError, analyze_ticket_message
from .config import get_gemini_api_key
from .database import get_db
from .models import Ticket
from .schemas import (
    HealthResponse,
    TicketCreate,
    TicketResponse,
    TicketReview,
    TicketUpdate,
)
from .seed import seed_on_startup
from .tools import build_support_tools

logger = logging.getLogger(__name__)
_app_logger = logging.getLogger("app")
if not _app_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s - %(message)s"))
    _app_logger.addHandler(_handler)
_app_logger.setLevel(logging.INFO)
_app_logger.propagate = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Seed starter orders, products, and knowledge base if tables exist and are empty."""
    seed_on_startup()
    yield


app = FastAPI(
    title="AI Customer Support Automation API",
    description="Version 2 REST API backed by PostgreSQL and Google Gemini tools.",
    version="2.0.0",
    lifespan=lifespan,
)


@app.exception_handler(SQLAlchemyError)
def sqlalchemy_exception_handler(
    request: Request, exc: SQLAlchemyError
) -> JSONResponse:
    """Return an actionable 503 error instead of an opaque 500 on DB errors."""
    logger.exception("Database error on %s %s", request.method, request.url.path)
    msg = str(exc).lower()
    if "does not exist" in msg or "no such table" in msg:
        detail = (
            "Required database tables do not exist yet. "
            "Run 'alembic upgrade head' inside backend/."
        )
    else:
        detail = (
            "Database connection failed. Ensure PostgreSQL is running "
            "('docker compose up -d') and .env matches."
        )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": detail},
    )


def _ticket_not_found(ticket_id: int) -> HTTPException:
    """Build a consistent 404 response for missing tickets."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Ticket {ticket_id} not found",
    )


def _run_ticket_analysis(db: Session, ticket: Ticket) -> TicketUpdate:
    """Build DB-backed tools for the ticket's customer and run Gemini triage."""
    tools = build_support_tools(
        db=db,
        customer_id=ticket.customer_id,
        current_ticket_id=ticket.id,
    )
    return analyze_ticket_message(
        ticket.customer_name,
        ticket.message,
        tools=tools,
        customer_id=ticket.customer_id,
    )


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify that the API, PostgreSQL database, and Gemini configuration are ready."""
    try:
        storage.check_database_connection(db)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL database is unreachable. Ensure Docker Postgres is running.",
        ) from exc

    return HealthResponse(
        status="ok",
        service="ai-customer-support-api",
        version="2.0.0",
        storage="postgresql",
        database="connected",
        ai_provider="gemini",
        ai_configured=get_gemini_api_key() is not None,
    )


@app.post(
    "/tickets",
    response_model=TicketResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Tickets"],
)
def create_ticket(
    payload: TicketCreate,
    db: Session = Depends(get_db),
) -> Ticket:
    """Create a ticket in PostgreSQL and run Gemini AI triage with DB tools."""
    ticket = storage.create_ticket(db, payload)
    try:
        ai_update = _run_ticket_analysis(db, ticket)
    except (AIConfigurationError, AIServiceError) as exc:
        logger.warning("Ticket %s saved without AI analysis: %s", ticket.id, exc)
        return ticket

    updated = storage.update_ticket(db, ticket.id, ai_update)
    return updated or ticket


@app.post("/tickets/{id}/analyze", response_model=TicketResponse, tags=["Tickets"])
def analyze_ticket(id: int, db: Session = Depends(get_db)) -> Ticket:
    """Run or re-run Gemini AI triage with DB tools on an existing ticket."""
    ticket = storage.get_ticket(db, id)
    if ticket is None:
        raise _ticket_not_found(id)

    try:
        ai_update = _run_ticket_analysis(db, ticket)
    except AIConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except AIServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    updated = storage.update_ticket(db, id, ai_update)
    if updated is None:
        raise _ticket_not_found(id)
    return updated


@app.get("/tickets", response_model=list[TicketResponse], tags=["Tickets"])
def list_tickets(
    processing_status: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Ticket]:
    """Retrieve persisted tickets, optionally filtered by processing or review status."""
    return storage.list_tickets(
        db,
        processing_status=processing_status,
        review_status=review_status,
    )


@app.get("/tickets/{id}", response_model=TicketResponse, tags=["Tickets"])
def get_ticket(id: int, db: Session = Depends(get_db)) -> Ticket:
    """Retrieve a single ticket by its numeric ID."""
    ticket = storage.get_ticket(db, id)
    if ticket is None:
        raise _ticket_not_found(id)
    return ticket


@app.patch("/tickets/{id}", response_model=TicketResponse, tags=["Tickets"])
def update_ticket(
    id: int,
    payload: TicketUpdate,
    db: Session = Depends(get_db),
) -> Ticket:
    """Partially update a persisted ticket."""
    updated = storage.update_ticket(db, id, payload)
    if updated is None:
        raise _ticket_not_found(id)
    return updated


@app.post("/tickets/{id}/review", response_model=TicketResponse, tags=["Tickets"])
def review_ticket(
    id: int,
    payload: TicketReview,
    db: Session = Depends(get_db),
) -> Ticket:
    """Record a human agent's review decision and mark the ticket resolved when approved."""
    reviewed = storage.review_ticket(db, id, payload)
    if reviewed is None:
        raise _ticket_not_found(id)
    return reviewed
