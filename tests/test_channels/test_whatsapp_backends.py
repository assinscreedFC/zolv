"""Tests CHAN-12 — WhatsApp backend factory: env-driven selection, Protocol surface.

RED phase: tests written BEFORE WhatsApp backend implementation.
Factory must select CloudApiBackend by default (WHATSAPP_BACKEND unset or 'cloudapi')
and WPPConnectBackend when WHATSAPP_BACKEND='wppconnect' — zero code change to switch.
"""
from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# Factory tests — CHAN-12 env-driven backend selection
# ---------------------------------------------------------------------------


def test_factory_cloudapi_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """WHATSAPP_BACKEND unset → make_backend() returns CloudApiBackend instance."""
    monkeypatch.delenv("WHATSAPP_BACKEND", raising=False)
    # Env vars needed by CloudApiBackend constructor (may read at init)
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "test-phone-id")
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "test-token")

    from src.channels.whatsapp import make_backend  # noqa: PLC0415

    backend = make_backend()
    assert type(backend).__name__ == "CloudApiBackend"


def test_factory_cloudapi_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    """WHATSAPP_BACKEND='cloudapi' → make_backend() returns CloudApiBackend."""
    monkeypatch.setenv("WHATSAPP_BACKEND", "cloudapi")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "test-phone-id")
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "test-token")

    from src.channels.whatsapp import make_backend  # noqa: PLC0415

    backend = make_backend()
    assert type(backend).__name__ == "CloudApiBackend"


def test_factory_wppconnect(monkeypatch: pytest.MonkeyPatch) -> None:
    """WHATSAPP_BACKEND='wppconnect' → make_backend() returns WPPConnectBackend."""
    monkeypatch.setenv("WHATSAPP_BACKEND", "wppconnect")
    monkeypatch.setenv("WPPCONNECT_TOKEN", "test-wpp-token")

    from src.channels.whatsapp import make_backend  # noqa: PLC0415

    backend = make_backend()
    assert type(backend).__name__ == "WPPConnectBackend"


@pytest.mark.asyncio
async def test_both_backends_have_send_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """Both CloudApiBackend and WPPConnectBackend expose async send_text(to, text)."""
    import inspect  # noqa: PLC0415

    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "test-phone-id")
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "test-token")
    monkeypatch.setenv("WPPCONNECT_TOKEN", "test-wpp-token")

    from src.channels.whatsapp.cloudapi import CloudApiBackend  # noqa: PLC0415
    from src.channels.whatsapp.wppconnect import WPPConnectBackend  # noqa: PLC0415

    cloud = CloudApiBackend()
    wpp = WPPConnectBackend()

    # Both must have send_text as an async callable
    assert callable(getattr(cloud, "send_text", None)), "CloudApiBackend missing send_text"
    assert callable(getattr(wpp, "send_text", None)), "WPPConnectBackend missing send_text"

    assert inspect.iscoroutinefunction(cloud.send_text), "CloudApiBackend.send_text must be async"
    assert inspect.iscoroutinefunction(wpp.send_text), "WPPConnectBackend.send_text must be async"
