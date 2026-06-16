"""CloudApiBackend — Meta WhatsApp Cloud API send backend (CHAN-11, default backend).

Sends messages via the Meta Graph API v19.0 using WHATSAPP_PHONE_NUMBER_ID
and WHATSAPP_ACCESS_TOKEN read from env at construction time.

Security:
- Tokens read from env only — never logged, never included in error messages (T-10-13).
- raise_for_status() propagates Meta API errors loudly (no silent swallow).
- Recipient phone (PII) — never logged (T-7-09).
"""
from __future__ import annotations

import logging
import os

import httpx

logger = logging.getLogger(__name__)

_GRAPH_API_VERSION = "v19.0"
_GRAPH_API_BASE = f"https://graph.facebook.com/{_GRAPH_API_VERSION}"


class CloudApiBackend:
    """Meta WhatsApp Cloud API backend — production default.

    Reads credentials from environment at construction time.
    send_text() posts to /{phone_number_id}/messages via Graph API.
    """

    def __init__(self) -> None:
        # Read at init — fail early if misconfigured (before first message)
        self._phone_number_id: str = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
        self._access_token: str = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
        # Tokens and phone_number_id: never logged (T-10-13)

    async def send_text(self, to: str, text: str) -> None:
        """Send a plain-text message via Meta Graph API.

        Args:
            to: Recipient phone number in international format (PII — never logged).
            text: Message body to send.

        Raises:
            httpx.HTTPStatusError: If Meta API returns a non-2xx response.
            RuntimeError: If WHATSAPP_PHONE_NUMBER_ID or WHATSAPP_ACCESS_TOKEN not set.
        """
        if not self._phone_number_id or not self._access_token:
            raise RuntimeError(
                "WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_ACCESS_TOKEN must be set"
            )

        url = f"{_GRAPH_API_BASE}/{self._phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": to,  # PII — never log
            "type": "text",
            "text": {"body": text},
        }
        headers = {"Authorization": f"Bearer {self._access_token}"}  # never log

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
