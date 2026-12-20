"""Background webhook helper for notifying n8n when a ticket is created."""

import logging
from typing import Any

import httpx

from .config import get_n8n_webhook_url

logger = logging.getLogger(__name__)


def notify_n8n_new_ticket(ticket_payload: dict[str, Any]) -> None:
    """Send a newly created ticket to n8n if N8N_WEBHOOK_URL is configured."""
    webhook_url = get_n8n_webhook_url()
    if not webhook_url:
        return

    try:
        response = httpx.post(webhook_url, json=ticket_payload, timeout=5.0)
        response.raise_for_status()
        logger.info(
            "Triggered n8n workflow for ticket %s (status=%s)",
            ticket_payload.get("id"),
            response.status_code,
        )
    except httpx.HTTPError as exc:
        logger.warning(
            "Failed to trigger n8n webhook for ticket %s at %s: %s",
            ticket_payload.get("id"),
            webhook_url,
            exc,
        )
