"""One card per product: other names people use, and what sets it apart.

Cards are written once by scripts/make_cards.py and kept in app/cards.json,
so a search never waits for a chat model. No file means no cards.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict

CARDS_PATH = Path(__file__).resolve().parents[1] / "cards.json"


class Card(TypedDict):
    also_called: list[str]
    stands_out: str


def load_cards(path: Path = CARDS_PATH) -> dict[str, Card]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
