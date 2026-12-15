"""Tests de src.agent.llm_json.parse_llm_json (JSON brut ou entouré d'un bloc Markdown)."""
import json

import pytest

from src.agent.llm_json import parse_llm_json


@pytest.mark.parametrize(
    "text",
    [
        '{"intent": "return"}',
        '  {"intent": "return"}\n',
        '```json\n{"intent": "return"}\n```',
        '```\n{"intent": "return"}\n```',
        '```JSON {"intent": "return"} ```',
    ],
)
def test_parse_llm_json_accepts_raw_and_fenced_json(text: str) -> None:
    assert parse_llm_json(text) == {"intent": "return"}


def test_parse_llm_json_raises_on_plain_text() -> None:
    with pytest.raises(json.JSONDecodeError):
        parse_llm_json("Vous avez 30 jours.")
