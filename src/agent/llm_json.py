"""Lecture du JSON renvoyé par un LLM, quel que soit le fournisseur.

Certains modèles (Gemini notamment) entourent leur JSON d'un bloc Markdown
```json ... ``` même quand le prompt demande du JSON seul.
"""
from __future__ import annotations

import json
import re

_FENCE = re.compile(r"^```[a-zA-Z]*\s*\n?(.*?)\n?\s*```$", re.DOTALL)


def parse_llm_json(text: str) -> dict:
    """Parse le JSON d'une réponse LLM, avec ou sans bloc Markdown autour.

    Raises:
        json.JSONDecodeError: si le contenu n'est pas du JSON.
    """
    stripped = text.strip()
    match = _FENCE.match(stripped)
    if match:
        stripped = match.group(1).strip()
    return json.loads(stripped)
