"""Tests d'intégration pour le router POST /admin/search — RAG-01/02/03, D-08.

RED Wave 0 : le router /admin/search n'existe pas encore → ces tests échouent
à l'exécution (404 ou ImportError de collection si le module manque).

Auth : X-Admin-Key requis (réutilise require_admin_key existant — Phase 2).
Body : {"query": str, "top_k": int, "top_n": int}
Response : liste de RankedPassage sérialisés en JSON.
"""
from __future__ import annotations

import math

import pytest
from httpx import AsyncClient
from pytest_httpx import HTTPXMock


@pytest.mark.asyncio
async def test_search_requires_admin_key(async_client: AsyncClient) -> None:
    """POST /admin/search sans X-Admin-Key retourne 401.

    Vérifie que l'endpoint est protégé par require_admin_key (anti-accès public).
    """
    response = await async_client.post(
        "/admin/search",
        json={"query": "commande", "top_k": 5, "top_n": 3},
        # Pas de header X-Admin-Key
    )
    assert response.status_code == 401, (
        f"POST /admin/search sans auth doit retourner 401, got {response.status_code}"
    )


@pytest.mark.asyncio
async def test_search_returns_passages(
    async_client: AsyncClient,
    admin_key: str,
    httpx_mock: HTTPXMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /admin/search avec X-Admin-Key retourne 200 et une liste de passages.

    Monkeypatch retrieve() pour éviter un appel DB/LiteLLM/Infinity réel en CI.
    Vérifie la structure JSON de la réponse (champs D-07).
    """
    from src.rag.models import RankedPassage
    import uuid

    # Stub du pipeline — retourne 2 passages pré-définis
    fake_passages = [
        RankedPassage(
            text="Délai de livraison standard : 3 à 5 jours ouvrés.",
            score=0.92,
            document_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            title="FAQ",
            source_url="https://example.com/faq",
            filename=None,
            page_no=None,
            headings=["Livraison"],
            chunk_index=1,
        ),
        RankedPassage(
            text="Vous disposez de 30 jours pour retourner un article.",
            score=0.75,
            document_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            title="Politique de retours",
            source_url=None,
            filename="politique-retours.pdf",
            page_no=1,
            headings=["Délai de retour"],
            chunk_index=0,
        ),
    ]

    async def _fake_retrieve(query: str, session: object, top_k: int = 20, top_n: int = 5) -> list[RankedPassage]:
        return fake_passages

    import src.routers.search as search_module
    monkeypatch.setattr(search_module, "retrieve", _fake_retrieve)

    response = await async_client.post(
        "/admin/search",
        json={"query": "délai livraison", "top_k": 10, "top_n": 5},
        headers={"X-Admin-Key": admin_key},
    )

    assert response.status_code == 200, (
        f"POST /admin/search avec auth doit retourner 200, got {response.status_code}: {response.text}"
    )

    data = response.json()
    assert isinstance(data, list), f"La réponse doit être une liste, got {type(data)}"
    assert len(data) == 2, f"Attendu 2 passages, got {len(data)}"

    # Vérification des champs D-07 sur le premier passage
    first = data[0]
    assert "text" in first, "Champ 'text' manquant dans la réponse"
    assert "score" in first, "Champ 'score' manquant dans la réponse"
    assert "document_id" in first, "Champ 'document_id' manquant dans la réponse"
    assert "chunk_index" in first, "Champ 'chunk_index' manquant dans la réponse"
    # source_url ou filename (selon source_type)
    assert "source_url" in first or "filename" in first, (
        "Champ 'source_url' ou 'filename' manquant dans la réponse (D-07)"
    )
