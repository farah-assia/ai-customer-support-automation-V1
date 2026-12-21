"""Pydantic schemas for ticket intake, AI triage updates, and API responses."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

UrgencyLevel = Literal["Low", "Medium", "High"]
ReviewDecision = Literal["Approved", "Edited", "Rejected"]


class HealthResponse(BaseModel):
    """Response model for the health check endpoint."""

    status: str
    service: str
    version: str
    storage: str
    database: str
    ai_provider: str
    ai_configured: bool


class TicketCreate(BaseModel):
    """Payload required when creating a new customer support ticket."""

    model_config = ConfigDict(str_strip_whitespace=True)

    customer_id: str = Field(..., min_length=1, examples=["C001"])
    customer_name: str = Field(..., min_length=1, examples=["Sara Benali"])
    customer_email: str = Field(..., min_length=3, examples=["sara@example.com"])
    message: str = Field(..., min_length=1, examples=["Where is my order #1052?"])

    @field_validator("customer_email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        """Perform a lightweight email sanity check without extra dependencies."""
        local, sep, domain = value.partition("@")
        if not sep or not local or "." not in domain:
            raise ValueError("customer_email must be a valid email address")
        return value


class TicketUpdate(BaseModel):
    """Partial update payload used by AI triage or human agents (PATCH)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    category: Optional[str] = Field(default=None, examples=["Order Inquiry"])
    intent: Optional[str] = Field(default=None, examples=["Check delivery status"])
    urgency: Optional[UrgencyLevel] = Field(default=None, examples=["Medium"])
    summary: Optional[str] = Field(
        default=None,
        examples=["Customer is asking for the delivery status of order #1052."],
    )
    extracted_entities: Optional[dict[str, Any]] = Field(
        default=None,
        examples=[{"order_number": "1052"}],
    )
    recommended_action: Optional[str] = Field(
        default=None,
        examples=["Look up order #1052 and confirm tracking status."],
    )
    suggested_reply: Optional[str] = None
    processing_status: Optional[str] = Field(
        default=None,
        examples=["Pending Human Review"],
    )
    human_review: Optional[bool] = None
    review_status: Optional[str] = Field(default=None, examples=["Pending Review"])
    final_reply: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    sent_by: Optional[str] = None
    sent_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None


class TicketReview(BaseModel):
    """Human-in-the-loop review payload to approve, edit, or reject a draft reply."""

    model_config = ConfigDict(str_strip_whitespace=True)

    reviewed_by: str = Field(..., min_length=1, examples=["support_agent_1"])
    review_status: ReviewDecision = Field(default="Approved", examples=["Approved"])
    final_reply: Optional[str] = Field(
        default=None,
        examples=["Hello Sara Benali, your order #1052 is currently Shipped."],
    )
    mark_as_sent: bool = True


class TicketResponse(BaseModel):
    """Full ticket representation returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: str
    customer_name: str
    customer_email: str
    message: str
    category: Optional[str] = None
    intent: Optional[str] = None
    urgency: Optional[UrgencyLevel] = None
    summary: Optional[str] = None
    extracted_entities: dict[str, Any] = Field(default_factory=dict)
    recommended_action: Optional[str] = None
    suggested_reply: Optional[str] = None
    processing_status: str = "New"
    human_review: bool = True
    review_status: str = "Pending Review"
    final_reply: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    sent_by: Optional[str] = None
    sent_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None
