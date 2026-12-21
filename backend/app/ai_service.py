"""Direct Google Gemini integration using structured JSON outputs."""

from typing import Literal, Optional

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field, ValidationError

from .config import get_gemini_api_key, get_gemini_model
from .schemas import TicketUpdate, UrgencyLevel

SupportCategory = Literal[
    "Order Inquiry",
    "Product Inquiry",
    "Pricing Inquiry",
    "Complaint",
    "Return/Refund",
    "Technical Support",
    "Feedback",
    "General Inquiry",
    "Other",
]


class AIConfigurationError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing or still set to a placeholder."""


class AIServiceError(RuntimeError):
    """Raised when the Gemini API request fails or returns an invalid payload."""


class ExtractedEntities(BaseModel):
    """Key entities extracted from a customer support message."""

    order_number: Optional[str] = Field(
        default=None, description="Order number or ID if mentioned in the message."
    )
    product_name: Optional[str] = Field(
        default=None, description="Product name if mentioned in the message."
    )
    tracking_number: Optional[str] = Field(
        default=None, description="Shipping tracking code if mentioned."
    )
    issue_type: Optional[str] = Field(
        default=None, description="Specific problem, technical issue, or return reason."
    )


class TicketAIResult(BaseModel):
    """Structured analysis schema enforced on Gemini's JSON response."""

    categories: list[SupportCategory] = Field(
        min_length=1,
        description="One or more matching customer support categories.",
    )
    intent: str = Field(description="Short phrase describing the customer's goal.")
    urgency: UrgencyLevel = Field(description="Priority level: Low, Medium, or High.")
    summary: str = Field(description="One-sentence summary of the customer message.")
    entities: ExtractedEntities = Field(default_factory=ExtractedEntities)
    recommended_action: str = Field(
        description="Recommended next step for the support team."
    )
    suggested_reply: str = Field(
        description=(
            "Polite draft reply addressed to the customer by name, ready for human review."
        )
    )


def build_ticket_prompt(customer_name: str, message: str) -> str:
    """Build the customer support triage prompt sent to Gemini."""
    return (
        "You are an AI customer support assistant.\n"
        "Analyze the incoming customer ticket and produce structured triage data "
        "plus a polite draft reply for human review.\n\n"
        "Rules:\n"
        "- Choose one or more categories from: Order Inquiry, Product Inquiry, "
        "Pricing Inquiry, Complaint, Return/Refund, Technical Support, Feedback, "
        "General Inquiry, Other.\n"
        "- Never invent order statuses, tracking numbers, delivery dates, prices, "
        "stock availability, or refund approvals.\n"
        "- Address the customer politely using their name if provided and keep the "
        "draft clear and concise so a support agent can verify and send it.\n\n"
        f"Customer name: {customer_name}\n"
        f"Customer message:\n{message}"
    )


def analyze_ticket_message(customer_name: str, message: str) -> TicketUpdate:
    """Call Gemini with structured output and return a TicketUpdate for PostgreSQL."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise AIConfigurationError(
            "GEMINI_API_KEY is not configured. Set it in .env at the repository root."
        )

    client = genai.Client(api_key=api_key)
    model_name = get_gemini_model()

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=build_ticket_prompt(customer_name, message),
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=TicketAIResult,
                temperature=0.2,
            ),
        )
    except errors.APIError as exc:
        raise AIServiceError(
            f"Gemini API error ({exc.code}): {exc.message}"
        ) from exc
    except Exception as exc:
        raise AIServiceError(f"Failed to contact Gemini API: {exc}") from exc

    parsed = _extract_parsed_result(response)
    unique_categories = list(dict.fromkeys(parsed.categories))

    return TicketUpdate(
        category=", ".join(unique_categories),
        intent=parsed.intent,
        urgency=parsed.urgency,
        summary=parsed.summary,
        extracted_entities=parsed.entities.model_dump(exclude_none=True),
        recommended_action=parsed.recommended_action,
        suggested_reply=parsed.suggested_reply,
        final_reply=parsed.suggested_reply,
        processing_status="Pending Human Review",
        human_review=True,
        review_status="Pending Review",
    )


def _extract_parsed_result(response: types.GenerateContentResponse) -> TicketAIResult:
    """Extract a validated TicketAIResult from Gemini's parsed or raw JSON text."""
    if isinstance(response.parsed, TicketAIResult):
        return response.parsed

    if response.text:
        try:
            return TicketAIResult.model_validate_json(response.text)
        except ValidationError as exc:
            raise AIServiceError(
                f"Gemini returned invalid structured JSON: {exc}"
            ) from exc

    raise AIServiceError("Gemini returned an empty response.")
