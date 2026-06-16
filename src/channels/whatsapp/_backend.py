"""WhatsApp backend Protocol — structural interface for send backends (CHAN-12).

Both CloudApiBackend (default) and WPPConnectBackend implement this Protocol.
Switching is env-only via make_backend() — zero code change required (CHAN-12).
"""
from __future__ import annotations

from typing import Protocol


class WhatsAppBackend(Protocol):
    """Structural protocol for WhatsApp send backends.

    Implementations: CloudApiBackend (production default), WPPConnectBackend (dev/demo only).
    Selection: make_backend() reads WHATSAPP_BACKEND env var — cloudapi if unset.
    """

    async def send_text(self, to: str, text: str) -> None:
        """Send a plain-text WhatsApp message to the recipient phone number.

        Args:
            to: Recipient phone number in international format (e.g. '33612345678').
                PII — never log.
            text: Message body to send.
        """
        ...
