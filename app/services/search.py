"""Hybrid product search: one score per product, then one decision per query.

    score = semantic_weight * semantic      how close the meaning is, 0 to 1
          + keyword_weight  * keyword       share of the words found, 0 to 1
          + exact_bonus                     the query contains this code or id
          + both_bonus                      both strategies put it in their top 5

`rank` puts every product in order. `search` decides what the customer sees: one
product, a question, or "not found". The evaluation reports both.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Mapping, Sequence

import numpy as np

from app.services.cards import Card
from app.services.embeddings import Embedder
from app.services.negation import split_query, stems_it_has
from app.services.text import compact, measures, normalise, tokens

_STOPWORDS = frozenset("a an and at for from i in is it my need of on or some the to want with".split())
_TOP_RANK = 5
_MIN_SUBSTRING = 4


@dataclass(frozen=True)
class SearchConfig:
    """Every number that shapes a result, in one place."""

    semantic_weight: float = 0.5
    keyword_weight: float = 0.5
    exact_bonus: float = 0.5
    both_bonus: float = 0.1
    # Raw cosine from this model sits near 0.54 for unrelated texts and near
    # 0.90 for the best matches, so that range is stretched to 0..1.
    cosine_floor: float = 0.55
    cosine_ceiling: float = 0.90
    auto_select_score: float = 0.60
    auto_select_gap: float = 0.10
    # Deliberately low. A wrong "we don't have it" loses a customer who was
    # ready to buy; a wrong "did you mean" costs one more message.
    not_found_score: float = 0.10
    max_options: int = 5
    # An option far behind the best one is noise in the question: "cable gland"
    # should offer two glands, not two glands and three cables.
    option_share: float = 0.70
    # Off only in the evaluation, to show what "not" does to a plain search.
    read_refusals: bool = True


@dataclass(frozen=True)
class Match:
    product: dict[str, Any]
    score: float
    semantic: float
    keyword: float
    exact: bool
    missing_numbers: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return self.product["id"]

    @property
    def confidence(self) -> float:
        """The score, capped at 1. It ranks products; it is not a probability."""
        return round(min(self.score, 1.0), 2)


@dataclass(frozen=True)
class SearchOutcome:
    status: str  # "selected", "needs_clarification" or "not_found"
    matches: list[Match] = field(default_factory=list)
    reason: str = ""


class HybridSearch:
    def __init__(
        self,
        products: Sequence[dict[str, Any]],
        embed: Embedder,
        config: SearchConfig | None = None,
        cards: Mapping[str, Card] | None = None,
    ):
        self.config = config or SearchConfig()
        self._cards = cards or {}
        self._products = list(products)
        self._embed = embed
        self._words = [
            set(tokens(f'{p["name"]} {p["code"]} {self._other_names(p)}')) for p in self._products
        ]
        self._compact = [(compact(p["name"]), compact(p["code"])) for p in self._products]
        self._measures = [
            measures(f'{p["name"]} {p["code"]} {p["description"]}') for p in self._products
        ]
        self._has = [
            stems_it_has(f'{p["name"]} {p["code"]}. {p["description"]}') for p in self._products
        ]
        self._known = frozenset().union(*self._has)
        self._names = frozenset().union(*(stems_it_has(self._other_names(p)) for p in self._products))
        self._vectors = embed([self._document(p) for p in self._products])

    def _other_names(self, product: dict[str, Any]) -> str:
        card = self._cards.get(product["id"])
        return ", ".join(card["also_called"]) if card else ""

    def _document(self, product: dict[str, Any]) -> str:
        text = f'{product["name"]}. {product["category"]}. {product["description"]}'
        other = self._other_names(product)
        return f"{product['name']}. Also called: {other}. {text}" if other else text

    def stands_out(self, product_id: str) -> str:
        card = self._cards.get(product_id)
        return card["stands_out"] if card else ""

    # -- the two strategies ----------------------------------------------

    def _semantic(self, query: str) -> np.ndarray:
        cosine = self._vectors @ self._embed([query])[0]
        low, high = self.config.cosine_floor, self.config.cosine_ceiling
        return np.clip((cosine - low) / (high - low), 0.0, 1.0)

    def _keyword(self, query: str) -> np.ndarray:
        wanted = [t for t in dict.fromkeys(tokens(query)) if t not in _STOPWORDS]
        joined = compact(query)
        scores = np.zeros(len(self._products))
        for i, words in enumerate(self._words):
            hits = [t for t in wanted if t in words]
            # A shared number alone is not evidence: "generator 5kva" and
            # "Measuring Tape 5m" have only the 5 in common.
            if any(t.isalpha() for t in hits):
                scores[i] = len(hits) / len(wanted)
            if len(joined) >= _MIN_SUBSTRING and any(joined in text for text in self._compact[i]):
                scores[i] = 1.0
        return scores

    def _exact(self, query: str) -> set[int]:
        """Rows whose code or id appears in the query as whole words.

        "CBL-PVC-25-TE" also contains "CBL-PVC-25", so only the longest wins.
        "cbl pvc 25" is the same code typed with spaces.
        """
        padded = f" {_spaced(query)} "
        found = {
            i: len(key)
            for i, product in enumerate(self._products)
            for key in (_spaced(product["code"]), _spaced(product["id"]))
            if f" {key} " in padded
        }
        return {i for i, length in found.items() if length == max(found.values())}

    def _missing(self, asked: set[tuple[str, str]], row: int) -> tuple[str, ...]:
        """Sizes in the query that this product does not have.

        "30a" is not met by a "30mA" product. A bare "30" is met by any 30.
        """
        have = self._measures[row]
        plain = {number for number, _ in have}
        return tuple(
            sorted(
                f"{number}{unit}"
                for number, unit in asked
                if (number, unit) not in have and (unit or number not in plain)
            )
        )

    # -- ranking and deciding --------------------------------------------

    def rank(self, query: str) -> list[Match]:
        """Every product, best first. One the customer ruled out scores 0."""
        cfg = self.config
        query, unwanted = (
            split_query(query, self._known, self._names) if cfg.read_refusals else (query, [])
        )
        semantic, keyword, exact = self._semantic(query), self._keyword(query), self._exact(query)
        in_both = _top(semantic) & _top(keyword)
        asked = measures(query)
        matches = [
            Match(
                product=product,
                score=round(
                    float(
                        cfg.semantic_weight * semantic[i]
                        + cfg.keyword_weight * keyword[i]
                        + cfg.exact_bonus * (i in exact)
                        + cfg.both_bonus * (i in in_both)
                    ),
                    3,
                ),
                semantic=round(float(semantic[i]), 3),
                keyword=round(float(keyword[i]), 3),
                exact=i in exact,
                missing_numbers=() if i in exact else self._missing(asked, i),
            )
            for i, product in enumerate(self._products)
        ]
        matches = [
            replace(m, score=0.0, semantic=0.0, keyword=0.0, exact=False)
            if any(group <= has for group in unwanted)
            else m
            for m, has in zip(matches, self._has)
        ]
        return sorted(matches, key=lambda m: (-m.score, m.id))

    def search(self, query: str) -> SearchOutcome:
        cfg = self.config
        if not tokens(query):
            return SearchOutcome("not_found", reason="empty query")
        ranked = self.rank(query)
        best, runner_up = ranked[0], ranked[1]
        # One shared word is weak evidence when the meaning has nothing in common:
        # "office chair" is not a question about an office light.
        word_only = best.semantic == 0 and best.keyword < 1 and not best.exact
        if best.score < cfg.not_found_score or word_only:
            return SearchOutcome("not_found", reason="nothing scored high enough")
        if best.exact and not runner_up.exact:
            return SearchOutcome("selected", [best], "the query names its code or id")
        bar = max(cfg.not_found_score, cfg.option_share * best.score)
        options = [m for m in ranked[: cfg.max_options] if m.score >= bar]
        if best.missing_numbers:
            return SearchOutcome("needs_clarification", options, "no product has that size")
        if best.score < cfg.auto_select_score:
            return SearchOutcome("needs_clarification", options, "low confidence")
        if best.score - runner_up.score < cfg.auto_select_gap:
            return SearchOutcome("needs_clarification", options, "too close to call")
        return SearchOutcome("selected", [best], "clear winner")


def _spaced(text: str) -> str:
    return " ".join(normalise(text).replace("-", " ").split())


def _top(scores: np.ndarray) -> set[int]:
    order = np.argsort(-scores, kind="stable")[:_TOP_RANK]
    return {int(i) for i in order if scores[i] > 0}
