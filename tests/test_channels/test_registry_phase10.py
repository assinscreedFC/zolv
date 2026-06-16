"""Tests Phase 10 — registration of SlackAdapter + WhatsAppAdapter in register_defaults (CHAN-10/11/13).

Wave 0 RED: register_defaults() n'enregistre pas encore slack/whatsapp → tests FAIL initialement.
"""
from __future__ import annotations

import os

import pytest

# Provide dummy env vars so adapters construct safely (lazy clients, no live credentials needed)
os.environ.setdefault("CHANNEL_SLACK_SECRET", "dummy-slack-secret-for-tests")
os.environ.setdefault("SLACK_BOT_TOKEN", "xoxb-dummy-token-for-tests")
os.environ.setdefault("CHANNEL_WHATSAPP_SECRET", "dummy-whatsapp-secret-for-tests")
os.environ.setdefault("WHATSAPP_VERIFY_TOKEN", "dummy-verify-token-for-tests")
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "dummy-token-for-tests")


def test_register_defaults_includes_slack() -> None:
    """Après register_defaults(), get('slack') retourne un adaptateur non-None (SlackAdapter)."""
    from src.channels.slack import SlackAdapter
    from src.channels.registry import get, register_defaults

    register_defaults()
    adapter = get("slack")
    assert adapter is not None, "register_defaults() doit enregistrer 'slack'"
    assert isinstance(adapter, SlackAdapter)


def test_register_defaults_includes_whatsapp() -> None:
    """Après register_defaults(), get('whatsapp') retourne un adaptateur non-None (WhatsAppAdapter)."""
    from src.channels.whatsapp import WhatsAppAdapter
    from src.channels.registry import get, register_defaults

    register_defaults()
    adapter = get("whatsapp")
    assert adapter is not None, "register_defaults() doit enregistrer 'whatsapp'"
    assert isinstance(adapter, WhatsAppAdapter)


def test_register_defaults_includes_slack_and_whatsapp() -> None:
    """register_defaults() registers both slack and whatsapp in a single call."""
    from src.channels.slack import SlackAdapter
    from src.channels.whatsapp import WhatsAppAdapter
    from src.channels.registry import get, register_defaults

    register_defaults()
    slack_adapter = get("slack")
    whatsapp_adapter = get("whatsapp")

    assert slack_adapter is not None
    assert whatsapp_adapter is not None
    assert isinstance(slack_adapter, SlackAdapter)
    assert isinstance(whatsapp_adapter, WhatsAppAdapter)


def test_register_defaults_does_not_break_existing_adapters() -> None:
    """register_defaults() with slack+whatsapp still keeps widget, email, telegram registered."""
    from src.channels.registry import get, register_defaults

    register_defaults()
    assert get("widget") is not None, "widget adapter must remain registered"
    assert get("email") is not None, "email adapter must remain registered"
    assert get("telegram") is not None, "telegram adapter must remain registered"
