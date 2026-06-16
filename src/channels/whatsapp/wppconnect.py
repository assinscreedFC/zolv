"""WPPConnectBackend — WPPConnect REST sidecar backend (CHAN-12, dev/demo only).

WARNING: WPPConnect automaton has a documented ~68% WhatsApp ban rate within 12 months.
This backend is FOR DEV AND DEMO USE ONLY. Never use in production.
Requires docker compose --profile wppconnect to start the WPPConnect sidecar.

Reads config from env:
- WPPCONNECT_BASE_URL (default: http://wppconnect:21465)
- WPPCONNECT_SESSION  (default: zolv)
- WPPCONNECT_TOKEN    (required for auth)

Security:
- Token read from env only — never logged (T-10-13).
- Recipient phone (PII) — never logged (T-7-09).
- Connection refused → propagated loudly (Pitfall 5 — fail loud, never silent).
"""
from __future__ import annotations

import logging
import os

import httpx

logger = logging.getLogger(__name__)

_DEFAULT_BASE_URL = "http://wppconnect:21465"
_DEFAULT_SESSION = "zolv"


class WPPConnectBackend:
    """WPPConnect REST sidecar backend — dev/demo only, high Meta ban risk.

    NOTE (Assumption A3 — wppconnect.io/swagger/): The send-message endpoint
    is assumed to be /api/{session}/send-message with JSON body {"phone": to, "message": text}.
    Verify against the live WPPConnect swagger before production use.

    WARNING emitted on construction — operationally visible without being noisy in prod
    (backend is only constructed when WHATSAPP_BACKEND=wppconnect, which is a deliberate choice).
    """

    def __init__(self) -> None:
        logger.warning(
            "WPPConnect backend is dev/demo only — high ban risk (~68%% in 12 months); "
            "not for production. Use WHATSAPP_BACKEND=cloudapi (default) for production."
        )
        self._base_url: str = os.environ.get("WPPCONNECT_BASE_URL", _DEFAULT_BASE_URL)
        self._session: str = os.environ.get("WPPCONNECT_SESSION", _DEFAULT_SESSION)
        self._token: str = os.environ.get("WPPCONNECT_TOKEN", "")
        # Token never logged (T-10-13)

    async def send_text(self, to: str, text: str) -> None:
        """Send a plain-text message via WPPConnect REST sidecar.

        NOTE: Endpoint shape assumed from wppconnect.io swagger (Assumption A3).
        Verify /api/{session}/send-message path against live swagger if issues arise.

        Args:
            to: Recipient phone number in international format (PII — never logged).
            text: Message body to send.

        Raises:
            httpx.ConnectError: If WPPConnect sidecar is not running (profile not started).
            httpx.HTTPStatusError: If WPPConnect returns a non-2xx response.
        """
        url = f"{self._base_url}/api/{self._session}/send-message"
        payload = {
            "phone": to,  # PII — never log
            "message": text,
        }
        headers = {"Authorization": f"Bearer {self._token}"}  # never log

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
