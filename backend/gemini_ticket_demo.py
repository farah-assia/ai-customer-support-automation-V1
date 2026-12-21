"""Milestone demo: call Google Gemini directly from Python using .env credentials."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_MESSAGE = "Where is my order #1052?"


def load_gemini_config() -> tuple[str, str]:
    """Step 1: Load GEMINI_API_KEY and optional GEMINI_MODEL from .env."""
    backend_dir = Path(__file__).resolve().parent
    repo_root = backend_dir.parent

    load_dotenv(backend_dir / ".env", override=False)
    load_dotenv(repo_root / ".env", override=False)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise ValueError(
            "GEMINI_API_KEY is missing. Add your real key to .env at the repository root."
        )

    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    return api_key, model_name


def get_customer_message() -> str:
    """Read a customer message from CLI args or interactive input."""
    if len(sys.argv) > 1:
        return " ".join(sys.argv[1:]).strip()

    entered = input(
        f"Enter a customer message (press Enter for default: '{DEFAULT_MESSAGE}'): "
    ).strip()
    return entered or DEFAULT_MESSAGE


def build_support_prompt(customer_message: str) -> str:
    """Build a concise support analysis prompt matching the project's 9 categories."""
    return (
        "You are an AI customer support message analyzer.\n"
        "Analyze the customer message below and identify:\n"
        "1. Category (Order Inquiry, Product Inquiry, Pricing Inquiry, Complaint, "
        "Return/Refund, Technical Support, Feedback, General Inquiry, or Other)\n"
        "2. Urgency (Low, Medium, or High)\n"
        "3. Short summary\n"
        "4. Recommended next action\n\n"
        f"Customer message:\n{customer_message}"
    )


def analyze_message(api_key: str, model_name: str, customer_message: str) -> str:
    """Steps 2-4: Create the Gemini client, send the message, and return the text."""
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=build_support_prompt(customer_message),
    )

    if not response.text:
        raise RuntimeError("Gemini returned an empty response (or was filtered).")
    return response.text.strip()


def _api_error_hint(code: int | None) -> str:
    """Return a beginner-friendly hint for common HTTP status codes."""
    if code in (401, 403):
        return "Check that GEMINI_API_KEY in .env is valid and active."
    if code == 404:
        return "Check that GEMINI_MODEL in .env is a valid model name."
    if code == 429:
        return "Rate limit or quota reached; wait briefly and try again."
    return "Verify network access and Gemini API service status."


def main() -> int:
    """Run the 6-step Gemini demo with explicit error handling."""
    try:
        api_key, model_name = load_gemini_config()
        customer_message = get_customer_message()

        print(f"\nSending message to {model_name}...")
        result = analyze_message(api_key, model_name, customer_message)

        # Step 5: Display the result
        print("\n--- Gemini Response ---")
        print(result)
        return 0

    # Step 6: Handle configuration, API, and unexpected errors
    except ValueError as exc:
        print(f"[Configuration Error] {exc}", file=sys.stderr)
        return 1
    except errors.APIError as exc:
        print(f"[Gemini API Error {exc.code}] {exc.message}", file=sys.stderr)
        print(f"Hint: {_api_error_hint(exc.code)}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"[Unexpected Error] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
