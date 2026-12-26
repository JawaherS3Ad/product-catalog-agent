"""Keeps every tool result inside the 2,000 character budget."""

from __future__ import annotations

import json
import re
from typing import Any

LIMIT = 2000


def dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def fit_product(payload: dict[str, Any], key: str = "product") -> dict[str, Any]:
    """Shorten the description inside `payload[key]` until the whole fits.

    Repeated sentences go first, because they cost space and say nothing new.
    If that is not enough, whole sentences go from the end. The result says
    what was removed, so the model never presents a cut text as complete.
    """
    if len(dump(payload)) <= LIMIT:
        return payload
    product = dict(payload[key])
    everything = sentences(product["description"])
    kept = list(dict.fromkeys(everything))
    repeated, cut = len(everything) - len(kept), 0
    while True:
        product["description"] = " ".join(kept)
        note = f"{repeated} repeated and {cut} closing sentences left out to stay under {LIMIT} characters"
        result = {**payload, key: product, "description_shortened": note}
        if len(dump(result)) <= LIMIT or not kept:
            return result
        kept.pop()
        cut += 1


def fit_list(payload: dict[str, Any], key: str) -> dict[str, Any]:
    """Drop entries from the end of `payload[key]` until the whole fits."""
    rows, result = list(payload[key]), payload
    while len(dump(result)) > LIMIT and rows:
        rows.pop()
        hidden = len(payload[key]) - len(rows)
        result = {
            **payload,
            key: rows,
            "not_shown": f"{hidden} more left out to stay under {LIMIT} characters; totals include them",
        }
    return result
