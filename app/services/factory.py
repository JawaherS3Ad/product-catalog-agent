"""Builds the search once, the same way for the agent and the evaluation."""

from __future__ import annotations

from app.services.cards import Card, load_cards
from app.services.embeddings import LocalEmbedder
from app.services.gateway import CatalogGateway
from app.services.search import HybridSearch, SearchConfig


def build_search(
    gateway: CatalogGateway | None = None,
    config: SearchConfig | None = None,
    cards: dict[str, Card] | None = None,
) -> HybridSearch:
    """`cards=None` reads app/cards.json; pass `{}` to search without cards."""
    gateway = gateway or CatalogGateway()
    cards = load_cards() if cards is None else cards
    return HybridSearch(gateway.all(), LocalEmbedder(), config, cards)
