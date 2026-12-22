"""Interactive Gemini tool-calling demo running directly against PostgreSQL."""

import argparse
import json
import sys
from typing import Any

from google import genai
from google.genai import errors, types

from app.config import get_gemini_api_key, get_gemini_model
from app.database import SessionLocal
from app.seed import seed_sample_data
from app.tools import build_support_tools

DEFAULT_CUSTOMER_ID = "C001"
DEFAULT_MESSAGE = "Does the X Laptop have 16 GB RAM, and is it available?"
MAX_TOOL_ROUNDS = 5

SAMPLE_CUSTOMERS: dict[str, str] = {
    "C001": "Sara Benali",
    "C002": "Adam Karim",
    "C003": "Lina Haddad",
    "C007": "Meriem Ali",
}


def run_multi_tool_demo(customer_id: str, customer_message: str) -> None:
    """Run a multi-turn manual tool-calling loop backed by PostgreSQL."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing in .env.")

    active_cid = customer_id.strip().upper()
    customer_name = SAMPLE_CUSTOMERS.get(active_cid, "Customer")

    db = SessionLocal()
    try:
        seed_sample_data(db)
        tools = build_support_tools(db=db, customer_id=active_cid)
        tool_registry = {fn.__name__: fn for fn in tools}

        client = genai.Client(api_key=api_key)
        model_name = get_gemini_model()

        system_instruction = (
            "You are an AI customer support assistant connected to PostgreSQL tools. "
            "Always call the relevant tools to look up orders, product details, stock, "
            "return policy, return eligibility, knowledge base articles, and customer "
            "order/ticket history before answering. "
            "If an order is not mentioned by number, call get_customer_orders() first. "
            "Never invent order status, stock, prices, delivery dates, or refund approval."
        )
        tool_config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.2,
        )

        prompt_text = (
            f"[Active Customer Context: customer_id={active_cid}, name={customer_name}]\n\n"
            f"Customer message:\n{customer_message}"
        )
        conversation: list[types.Content] = [
            types.Content(role="user", parts=[types.Part.from_text(text=prompt_text)])
        ]

        print(f"\nCustomer: {customer_name} ({active_cid})")
        print(f"Message : {customer_message}")

        for round_num in range(1, MAX_TOOL_ROUNDS + 1):
            print(f"\n--- [Round {round_num}] Calling {model_name} ---")
            response = client.models.generate_content(
                model=model_name,
                contents=conversation,
                config=tool_config,
            )

            if not response.function_calls:
                print("\n=== Final Answer from Gemini ===")
                print(response.text or "(empty response)")
                return

            if response.candidates and response.candidates[0].content:
                conversation.append(response.candidates[0].content)

            tool_response_parts: list[types.Part] = []
            for call in response.function_calls:
                args = call.args or {}
                print(f"  [Gemini requested] {call.name}({json.dumps(args)})")

                tool_fn = tool_registry.get(call.name)
                if tool_fn is None:
                    result: dict[str, Any] = {"error": f"Unknown tool '{call.name}'"}
                else:
                    result = tool_fn(**args)

                print(f"  [PostgreSQL returned] {json.dumps(result)}")
                tool_response_parts.append(
                    types.Part.from_function_response(
                        name=call.name,
                        response={"result": result},
                    )
                )

            # Gemini generate_content requires role='user' for function_response turns
            conversation.append(types.Content(role="user", parts=tool_response_parts))

        print(f"\nStopped after {MAX_TOOL_ROUNDS} tool rounds without a final reply.")
    finally:
        db.close()


def parse_args() -> tuple[str, str]:
    """Read optional --customer and message arguments, or prompt interactively."""
    parser = argparse.ArgumentParser(
        description="Gemini multi-tool customer support demo backed by PostgreSQL."
    )
    parser.add_argument(
        "-c", "--customer",
        default=None,
        help=f"Customer ID for context (e.g. C001, C002, C003). Default: {DEFAULT_CUSTOMER_ID}",
    )
    parser.add_argument("message", nargs="*", help="Customer support message.")
    args = parser.parse_args()

    customer_id = args.customer
    message = " ".join(args.message).strip()

    if customer_id is None and not message:
        entered_cid = input(
            f"Customer ID (C001, C002, C003, C007 | Enter for {DEFAULT_CUSTOMER_ID}): "
        ).strip()
        customer_id = entered_cid or DEFAULT_CUSTOMER_ID
        entered_msg = input(
            f"Customer message (Enter for '{DEFAULT_MESSAGE}'): "
        ).strip()
        message = entered_msg or DEFAULT_MESSAGE
    else:
        customer_id = customer_id or DEFAULT_CUSTOMER_ID
        message = message or DEFAULT_MESSAGE

    return customer_id, message


def main() -> int:
    """CLI entrypoint with error handling."""
    try:
        customer_id, message = parse_args()
        run_multi_tool_demo(customer_id, message)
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
