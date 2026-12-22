"""Direct Google Gemini integration with PostgreSQL tool calling + structured outputs."""

import json
import logging
import time
from collections.abc import Callable, Sequence
from typing import Any, Literal, Optional

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field, ValidationError

from .config import get_gemini_api_key, get_gemini_model
from .schemas import TicketUpdate, UrgencyLevel

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 5
TRANSIENT_STATUS_CODES = {429, 500, 503}
MAX_GEMINI_ATTEMPTS = 3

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
        default=None, description="Order number or ID if mentioned or resolved via tools."
    )
    product_name: Optional[str] = Field(
        default=None, description="Product name if mentioned or resolved via tools."
    )
    tracking_number: Optional[str] = Field(
        default=None, description="Shipping tracking code if found."
    )
    issue_type: Optional[str] = Field(
        default=None, description="Specific problem, technical issue, or return reason."
    )


class TicketAIResult(BaseModel):
    """Structured analysis schema enforced on Gemini's final JSON response."""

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
            "Polite, factual draft reply addressed to the customer by name, using "
            "verified tool results and ready for human review."
        )
    )


def build_ticket_prompt(
    customer_name: str,
    message: str,
    customer_id: Optional[str] = None,
    tool_facts: Optional[list[dict[str, Any]]] = None,
    grounded_notes: str = "",
) -> str:
    """Build the final structured-triage prompt using any gathered tool facts."""
    lines = [
        "You are an AI customer support assistant.",
        "Produce structured triage data and a polite draft reply for human review.",
        "",
        "Rules:",
        "- Choose one or more categories from: Order Inquiry, Product Inquiry, "
        "Pricing Inquiry, Complaint, Return/Refund, Technical Support, Feedback, "
        "General Inquiry, Other.",
        "- Use ONLY facts verified in the tool results below. Never invent order "
        "statuses, tracking numbers, delivery dates, prices, stock counts, or "
        "refund approvals.",
        "- Address the customer politely by name and clearly state when human "
        "review is required (especially for complaints, returns, refunds, or "
        "missing information).",
        "",
        f"Customer name: {customer_name}",
    ]
    if customer_id:
        lines.append(f"Customer ID: {customer_id}")
    lines.append(f"Customer message:\n{message}")

    if tool_facts:
        lines.append("\nVerified tool results from PostgreSQL:")
        lines.append(json.dumps(tool_facts, indent=2, default=str))
    if grounded_notes:
        lines.append(f"\nAssistant grounded draft notes:\n{grounded_notes}")

    return "\n".join(lines)


def _call_gemini(
    client: genai.Client,
    model_name: str,
    contents: Any,
    config: types.GenerateContentConfig,
) -> types.GenerateContentResponse:
    """Invoke Gemini with short retries on transient 429/500/503 errors."""
    for attempt in range(1, MAX_GEMINI_ATTEMPTS + 1):
        try:
            return client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
        except errors.APIError as exc:
            if exc.code in TRANSIENT_STATUS_CODES and attempt < MAX_GEMINI_ATTEMPTS:
                wait_seconds = float(attempt)
                logger.warning(
                    "Transient Gemini error (%s) on attempt %s/%s; retrying in %.1fs...",
                    exc.code,
                    attempt,
                    MAX_GEMINI_ATTEMPTS,
                    wait_seconds,
                )
                time.sleep(wait_seconds)
                continue
            raise AIServiceError(
                f"Gemini API error ({exc.code}): {exc.message}"
            ) from exc
        except Exception as exc:
            raise AIServiceError(f"Failed to contact Gemini API: {exc}") from exc

    raise AIServiceError("Gemini API call failed after retries.")


def _run_tool_loop(
    client: genai.Client,
    model_name: str,
    customer_name: str,
    message: str,
    tools: Sequence[Callable[..., dict[str, Any]]],
    customer_id: Optional[str] = None,
) -> tuple[list[dict[str, Any]], str]:
    """Phase 1: let Gemini call database tools manually until it finishes gathering facts."""
    tool_registry = {fn.__name__: fn for fn in tools}
    system_instruction = (
        "You are an AI customer support assistant connected to PostgreSQL tools. "
        "Always call the relevant tools to look up order status, product details, "
        "stock, return policy, return eligibility, knowledge base articles, and "
        "customer order/ticket history before answering. "
        "If an order is not mentioned by number, call get_customer_orders() first. "
        "Never invent facts not returned by a tool."
    )
    tool_config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=list(tools),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.2,
    )

    context_header = f"Customer name: {customer_name}"
    if customer_id:
        context_header = f"Customer ID: {customer_id} | {context_header}"
    prompt = f"[{context_header}]\n\nCustomer message:\n{message}"

    conversation: list[types.Content] = [
        types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
    ]
    collected_facts: list[dict[str, Any]] = []

    for round_num in range(1, MAX_TOOL_ROUNDS + 1):
        response = _call_gemini(client, model_name, conversation, tool_config)
        if not response.function_calls:
            return collected_facts, (response.text or "").strip()

        if response.candidates and response.candidates[0].content:
            conversation.append(response.candidates[0].content)

        tool_response_parts: list[types.Part] = []
        for call in response.function_calls:
            args = call.args or {}
            logger.info("[Tool Call] Round %s -> %s(%s)", round_num, call.name, args)
            tool_fn = tool_registry.get(call.name)
            if tool_fn is None:
                result: dict[str, Any] = {"error": f"Unknown tool '{call.name}'"}
            else:
                result = tool_fn(**args)

            logger.info(
                "[Tool Result] %s -> %s",
                call.name,
                json.dumps(result, default=str),
            )
            collected_facts.append({"tool": call.name, "args": args, "result": result})
            tool_response_parts.append(
                types.Part.from_function_response(
                    name=call.name,
                    response={"result": result},
                )
            )

        # Gemini generate_content requires role='user' for function_response turns
        conversation.append(types.Content(role="user", parts=tool_response_parts))

    logger.warning("Reached MAX_TOOL_ROUNDS=%s during Gemini tool loop", MAX_TOOL_ROUNDS)
    return collected_facts, ""


def analyze_ticket_message(
    customer_name: str,
    message: str,
    tools: Optional[Sequence[Callable[..., dict[str, Any]]]] = None,
    customer_id: Optional[str] = None,
) -> TicketUpdate:
    """Gather facts via tools (if provided) and return a structured TicketUpdate."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise AIConfigurationError(
            "GEMINI_API_KEY is not configured. Set it in .env at the repository root."
        )

    client = genai.Client(api_key=api_key)
    model_name = get_gemini_model()

    tool_facts: list[dict[str, Any]] = []
    grounded_notes = ""
    if tools:
        tool_facts, grounded_notes = _run_tool_loop(
            client=client,
            model_name=model_name,
            customer_name=customer_name,
            message=message,
            tools=tools,
            customer_id=customer_id,
        )

    structured_prompt = build_ticket_prompt(
        customer_name=customer_name,
        message=message,
        customer_id=customer_id,
        tool_facts=tool_facts,
        grounded_notes=grounded_notes,
    )
    structured_response = _call_gemini(
        client,
        model_name,
        structured_prompt,
        types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=TicketAIResult,
            temperature=0.2,
        ),
    )

    parsed = _extract_parsed_result(structured_response)
    unique_categories = list(dict.fromkeys(parsed.categories))
    extracted_entities = parsed.entities.model_dump(exclude_none=True)
    logger.info(
        "[AI Triage] categories=%s urgency=%s entities=%s",
        unique_categories,
        parsed.urgency,
        extracted_entities,
    )

    return TicketUpdate(
        category=", ".join(unique_categories),
        intent=parsed.intent,
        urgency=parsed.urgency,
        summary=parsed.summary,
        extracted_entities=extracted_entities,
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
