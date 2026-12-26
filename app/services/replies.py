"""What the customer reads, when it is a fact: written here, not by the chat model."""

from __future__ import annotations

import re
from typing import Any, Sequence

from langchain_core.messages import AnyMessage, HumanMessage, ToolMessage

SHOWN_ITEMS = 5
_CODE_IN_BRACKETS = re.compile(r"\s*\((?:[Cc]ode:?\s*)?([A-Z0-9]+(?:[-/][A-Z0-9]+)+)\)")
# Outside brackets only a full code counts, so "UV-C" or "10-20" is left alone.
_BARE_CODE = re.compile(r"\b[A-Z]+[A-Z0-9]*(?:[-\u2013/][A-Z0-9]+){2,}\b")
_SENTENCE_END = re.compile(r"(?<=[.!?])[ \t]+")
# The model's own copy of the shortlist, with any bullets under it.
_OWN_LIST = re.compile(r"^\W*your shortlist\b.*(?:\n+\s*(?:[-*\u2022]|\d+[.)]) .*)*", re.I | re.M)
_OWN_TOTAL = re.compile(r"^\W*total\b.*\d.*\n?", re.I | re.M)
_OWN_ITEM = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\W*\d+ x .*\n?", re.M)

Results = Sequence[tuple[str, dict[str, Any]]]


def price_tag(product: dict[str, Any]) -> str:
    if product["price"] is None:
        return "Price not in the catalog"
    return f'{product["price"]:.2f} {product["currency"]} per {product["uom"]}'


def totals(items: Sequence[dict[str, Any]]) -> dict[str, float]:
    """One total per currency. Items without a price are not in it."""
    sums: dict[str, float] = {}
    for i in items:
        if i["price"] is not None:
            sums[i["currency"]] = round(sums.get(i["currency"], 0) + i["price"] * i["quantity"], 2)
    return sums


def questions(results: Results) -> str:
    """Every open question of this step. Numbers run on, so "3" means one thing only."""
    lines, number = [], 0
    for _, result in results:
        lines.append(result["question"])
        for o in result["options"]:
            number += 1
            about = o.get("difference") or o["detail"]
            lines.append(f'{number}. {o["name"]} ({o["code"]}): {about} {o["price"]}.')
        lines.append("")
    return "\n".join(lines).strip()


def shortlist(items: Sequence[dict[str, Any]], everything: bool = False) -> str:
    if not items:
        return "Your shortlist is empty."
    shown = items if everything else items[-SHOWN_ITEMS:]
    # The code is needed: two different products share one name.
    lines = [
        f'{i["quantity"]}{"" if i["uom"] == "PCS" else " " + i["uom"]} x {i["name"]} ({i["code"]})'
        for i in shown
    ]
    if hidden := len(items) - len(shown):
        lines.append(f"and {hidden} more")
    text = "Your shortlist:\n- " + "\n- ".join(lines) if everything else "Your shortlist: " + ", ".join(lines)
    total = ", ".join(f"{amount:.2f} {currency}" for currency, amount in totals(items).items())
    unpriced = [i["name"] for i in items if i["price"] is None]
    return (
        text
        + (f"\nTotal: {total}" if total else "")
        + (f"\nNo price in the catalog for {', '.join(unpriced)}." if unpriced else "")
    )


def what_happened(results: Results) -> str:
    """One plain line for each change to the list, or each refused one."""
    lines = []
    for name, r in results:
        if name != "add_to_shortlist":
            continue
        if r["status"] == "error":
            lines.append(r["message"])
        elif r["status"] == "added":
            lines.append(" ".join([f'Added {r["added"]} x {r["name"]}.', *r["warnings"]]))
        else:
            lines.append(f'{r["name"]}: now {r["now_on_list"]} on your list.')
    return "\n".join(lines)


def found_not_added(results: Results) -> str:
    added = {r["id"] for name, r in results if name == "add_to_shortlist" and "id" in r}
    found = {
        r["product"]["id"]: r["product"]
        for name, r in results
        if name == "search_products" and r["status"] == "selected"
    }
    return "\n".join(
        f'Found: {p["name"]} ({p["code"]}). {price_tag(p)}. It is not on your list yet.'
        for i, p in found.items()
        if i not in added
    )


def without_unknown_codes(text: str, messages: Sequence[AnyMessage]) -> str:
    """Drop a product code that no tool returned and no customer typed.

    In brackets only the code goes. In the middle of a sentence the sentence goes too,
    because the rest of it describes a product that does not exist. Case is ignored: the
    catalog itself has "sw-2g-13a".
    """
    known = " ".join(m.text for m in messages if isinstance(m, (ToolMessage, HumanMessage))).lower()
    text = _CODE_IN_BRACKETS.sub(lambda m: m.group() if m.group(1).lower() in known else "", text)
    lines = [
        " ".join(
            sentence
            for sentence in _SENTENCE_END.split(line)
            if all(code.lower() in known for code in _BARE_CODE.findall(sentence))
        )
        for line in text.split("\n")
    ]
    kept = "\n".join(lines).strip()
    return kept if kept or not text.strip() else "I do not have that product code in the catalog."


def without_own_list(text: str, items: Sequence[dict[str, Any]]) -> str:
    """Take out the model's copy of the shortlist. In a real run its total was wrong."""
    names = [i["name"] for i in items]
    text = _OWN_TOTAL.sub("", _OWN_LIST.sub("", text))
    return _OWN_ITEM.sub(lambda m: "" if any(n in m.group() for n in names) else m.group(), text).strip()
