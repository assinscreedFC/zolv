"""Tests Phase 9 — registration of EmailAdapter + TelegramAdapter in register_defaults (CHAN-07/09).

Wave 0 RED: register_defaults() n'enregistre pas encore email/telegram → tests FAIL initialement.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "dummy-token-for-tests")

from src.channels.email import EmailAdapter
from src.channels.registry import get, register_defaults
from src.channels.telegram import TelegramAdapter
from src.channels.widget import WidgetAdapter


def test_register_defaults_registers_email() -> None:
    """Après register_defaults(), get('email') retourne une instance EmailAdapter."""
    register_defaults()
    adapter = get("email")
    assert adapter is not None, "register_defaults() doit enregistrer 'email'"
    assert isinstance(adapter, EmailAdapter)


def test_register_defaults_registers_telegram() -> None:
    """Après register_defaults(), get('telegram') retourne une instance TelegramAdapter."""
    register_defaults()
    adapter = get("telegram")
    assert adapter is not None, "register_defaults() doit enregistrer 'telegram'"
    assert isinstance(adapter, TelegramAdapter)


def test_register_defaults_keeps_widget() -> None:
    """Après register_defaults(), get('widget') retourne toujours une instance WidgetAdapter (pas de régression)."""
    register_defaults()
    adapter = get("widget")
    assert adapter is not None, "register_defaults() doit conserver 'widget'"
    assert isinstance(adapter, WidgetAdapter)
