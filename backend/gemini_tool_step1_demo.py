"""Step 1 Tool Calling Demo: manual loop with one tool (get_order_status)."""

import json
import sys
from typing import Any

from google import genai
from google.genai import errors, types

from app.config import get_gemini_api_key, get_gemini_model

DEFAULT_MESSAGE = "Where is my order #1052?"

# Sample orders matching database/sample-data.xlsx (Orders tab)
SAMPLE_ORDERS: dict[str, dict[str, str]] = {
    "1052": {
        "order_id": "1052",
        "customer_id": "C001",
        "product_name": "X Laptop",
        "order_status": "Processing",
        "delivery_status": "Shipped",
        "expected_delivery": "2026-12-06",
        "tracking_number": "TRK-1052-AL",
    },
    "1053": {
        "order_id": "1053",
        "customer_id": "C002",
        "product_name": "Wireless Headphones",
        "order_status": "Completed",
        "delivery_status": "Delivered",
        "delivered_at": "2026-12-03",
        "tracking_number": "TRK-1053-AL",
    },
    "1054": {
        "order_id": "1054",
        "customer_id": "C003",
        "product_name": "Wireless Headphones",
        "order_status": "Completed",
        "delivery_status": "Delivered",
        "delivered_at": "2026-12-02",
        "tracking_number": "TRK-1054-AL",
    },
    "1055": {
        "order_id": "1055",
        "customer_id": "C007",
        "product_name": "Y Laptop",
        "order_status": "Completed",
        "delivery_status": "Delivered",
        "delivered_at": "2026-12-03",
        "tracking_number": "TRK-1055-AL",
    },
}


def get_order_status(order_number: str) -> dict[str, Any]:
    """Look up order status, delivery status, and tracking number for an order.

    Args:
        order_number: The numeric order identifier, such as "1052" or "#1052".
    """
    normalized = str(order_number).strip().lstrip("#")
    order = SAMPLE_ORDERS.get(normalized)
    if order is None:
        return {
            "found": False,
            "order_number": normalized,
            "message": f"No order found with number {normalized}.",
        }
    return {"found": True, **order}


TOOL_REGISTRY = {
    "get_order_status": get_order_status,
}


def get_customer_message() -> str:
    """Read the customer message from CLI args or interactive input."""
    if len(sys.argv) > 1:
        return " ".join(sys.argv[1:]).strip()
    entered = input(
        f"Enter a customer message (press Enter for default: '{DEFAULT_MESSAGE}'): "
    ).strip()
    return entered or DEFAULT_MESSAGE


def run_tool_calling_demo(customer_message: str) -> None:
    """Run one full manual tool-calling cycle and print every step."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing in .env.")

    client = genai.Client(api_key=api_key)
    model_name = get_gemini_model()

    # Disable automatic execution so we can inspect each step manually
    tool_config = types.GenerateContentConfig(
        tools=[get_order_status],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.2,
    )

    user_turn = types.Content(
        role="user",
        parts=[types.Part.from_text(text=customer_message)],
    )

    print(f"\n[STEP 1] Sending customer message to {model_name} with tool 'get_order_status'...")
    print(f"Customer message: {customer_message}")
    first_response = client.models.generate_content(
        model=model_name,
        contents=[user_turn],
        config=tool_config,
    )

    # Check whether Gemini asked to call a tool or answered directly
    if not first_response.function_calls:
        print("\n[STEP 2] Gemini did NOT request any tool. Direct reply:")
        print(first_response.text or "(empty response)")
        return

    model_turn = first_response.candidates[0].content
    tool_response_parts: list[types.Part] = []

    for call in first_response.function_calls:
        print("\n[STEP 2] Gemini requested a function call:")
        print(f"  Function name : {call.name}")
        print(f"  Arguments     : {json.dumps(call.args, indent=2)}")

        # Execute the matching Python function
        tool_fn = TOOL_REGISTRY.get(call.name)
        if tool_fn is None:
            tool_result: dict[str, Any] = {"error": f"Unknown tool '{call.name}'"}
        else:
            args = call.args or {}
            tool_result = tool_fn(**args)

        print("\n[STEP 3] Python executed the function and got:")
        print(f"  {json.dumps(tool_result, indent=2)}")

        tool_response_parts.append(
            types.Part.from_function_response(
                name=call.name,
                response={"result": tool_result},
            )
        )

    tool_turn = types.Content(role="user", parts=tool_response_parts)

    print("\n[STEP 4] Sending the tool result back to Gemini for the final answer...")
    final_response = client.models.generate_content(
        model=model_name,
        contents=[user_turn, model_turn, tool_turn],
        config=tool_config,
    )

    print("\n--- Final Answer from Gemini ---")
    print(final_response.text or "(empty final response)")


def main() -> int:
    """Entrypoint with clear error handling."""
    try:
        message = get_customer_message()
        run_tool_calling_demo(message)
        return 0
    except ValueError as exc:
        print(f"[Configuration Error] {exc}", file=sys.stderr)
        return 1
    except errors.APIError as exc:
        print(f"[Gemini API Error {exc.code}] {exc.message}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"[Unexpected Error] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
