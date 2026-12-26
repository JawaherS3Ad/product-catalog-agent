"""What the conversation itself can prove, whatever the chat model says."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any, Sequence

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage

from app.services.text import normalise, tokens


def customer_lines(messages: Sequence[AnyMessage]) -> list[str]:
    return [m.text for m in messages if isinstance(m, HumanMessage)]


def shown_by_search(messages: Sequence[AnyMessage]) -> set[str]:
    """Ids that search_products has returned in this conversation."""
    shown: set[str] = set()
    for message in messages:
        if not isinstance(message, ToolMessage) or message.name != "search_products":
            continue
        try:
            result = json.loads(message.text)
        except json.JSONDecodeError:  # a framework error, not one of our results
            continue
        products = result.get("options") or [result.get("product")]
        shown.update(p["id"] for p in products if p)
    return shown


def typed_by_customer(messages: Sequence[AnyMessage], keys: Sequence[str]) -> bool:
    """True when one of `keys` was typed as a whole.

    "CBL-PVC-25" does not count as typed inside "CBL-PVC-25-TE".
    """
    return any(
        re.search(rf"(?<![\w-]){re.escape(normalise(key))}(?![\w-])", normalise(line))
        for line in customer_lines(messages)
        for key in keys
    )


_BARE_NUMBER = re.compile(r"^\W*(?:(?:option|number|no)\W*)?(\d{1,2})\W*$", re.I)


def id_picked_by_number(messages: Sequence[AnyMessage]) -> str | None:
    """The id of option 2 when the customer answered a list of options with just "2".

    Read from the search results behind the question, not from its text: two
    different products can share a name and even a code.
    """
    asked = next(
        (n for n in range(len(messages) - 1, -1, -1) if isinstance(messages[n], HumanMessage)), 0
    )
    number = _BARE_NUMBER.match(messages[asked].text) if asked else None
    if not number:
        return None
    options: list[str] = []
    for message in reversed(messages[: asked - 1]):  # asked - 1 is the question itself
        if not isinstance(message, ToolMessage):
            break
        if message.name == "search_products":
            found = json.loads(message.text).get("options") or []
            options = [o["id"] for o in found] + options
    n = int(number.group(1))
    return options[n - 1] if len(options) > 1 and 0 < n <= len(options) else None


def words_not_said(messages: Sequence[AnyMessage], query: str) -> list[str]:
    """Words in a search that the customer never typed. Plurals and typos are forgiven."""
    said = {word for line in customer_lines(messages) for word in tokens(line)}
    return [
        word
        for word in tokens(query)
        if not (word.isalpha() and len(word) <= 2)
        and word not in said
        and not (word.isalpha() and any(_alike(word, other) for other in said))
    ]


def _alike(a: str, b: str) -> bool:
    return SequenceMatcher(None, a, b).ratio() >= 0.8


def adding_now(messages: Sequence[AnyMessage]) -> bool:
    """True when the model asked for an add in the same step as this call."""
    latest = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
    return bool(latest) and any(c["name"] == "add_to_shortlist" for c in latest.tool_calls)


def ledger_line(
    messages: Sequence[AnyMessage], product_id: str, quantity: int, refused: str = "", action: str = "added"
) -> dict[str, Any]:
    said = customer_lines(messages)
    return {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "action": "refused" if refused else action,
        "product_id": product_id[:40],
        "quantity": quantity,
        "customer_said": said[-1][:200] if said else "",
        **({"reason": refused} if refused else {}),
    }
