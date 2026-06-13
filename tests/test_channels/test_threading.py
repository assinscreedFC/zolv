"""Tests get_or_create_conversation — threading (channel, external_id) → conversation_id.

CHAN-06 Wave 0: vérifie que les clients récurrents sur le même canal obtiennent
toujours le même conversation_id, et que le même external_id sur deux canaux
différents génère deux conversations indépendantes.

Utilise des external_ids uniques (suffixe UUID) pour éviter les collisions
avec des données pré-existantes (DB de test partagée — décision Phase 06).
"""
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.channels._db import get_or_create_conversation


pytestmark = pytest.mark.asyncio


async def test_same_external_id_returns_same_conversation(
    db_session: AsyncSession,
) -> None:
    """Deux appels avec (channel, external_id) identique → même conversation_id."""
    unique_suffix = str(uuid.uuid4())[:8]
    external_id = f"tg-{unique_suffix}"

    conv_id_first = await get_or_create_conversation(
        db_session, channel="telegram", external_id=external_id
    )
    conv_id_second = await get_or_create_conversation(
        db_session, channel="telegram", external_id=external_id
    )

    assert conv_id_first == conv_id_second, (
        "Le même (channel, external_id) doit retourner le même conversation_id"
    )


async def test_new_external_id_creates_new_conversation(
    db_session: AsyncSession,
) -> None:
    """Premier contact avec external_id inconnu crée une nouvelle conversation (non None)."""
    unique_suffix = str(uuid.uuid4())[:8]
    external_id = f"tg-new-{unique_suffix}"

    conv_id = await get_or_create_conversation(
        db_session, channel="telegram", external_id=external_id
    )

    assert conv_id is not None, "get_or_create_conversation doit retourner un UUID non None"
    assert isinstance(conv_id, uuid.UUID), f"Attendu uuid.UUID, obtenu: {type(conv_id)}"


async def test_same_external_id_different_channels_independent(
    db_session: AsyncSession,
) -> None:
    """Le même external_id sur deux canaux différents → deux conversations indépendantes."""
    unique_suffix = str(uuid.uuid4())[:8]
    external_id = f"user-{unique_suffix}@example.com"

    conv_email = await get_or_create_conversation(
        db_session, channel="email", external_id=external_id
    )
    conv_telegram = await get_or_create_conversation(
        db_session, channel="telegram", external_id=external_id
    )

    assert conv_email != conv_telegram, (
        "Le même external_id sur deux canaux différents doit créer deux conversations distinctes"
    )
