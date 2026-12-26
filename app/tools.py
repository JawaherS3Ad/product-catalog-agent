"""The four tools. Each returns a dict, or a Command when it changes state."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any, Dict, Union

from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool, InjectedToolCallId, tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from app.services import receipts, replies
from app.services.gateway import CatalogGateway, ProductNotFound
from app.services.payload import dump, fit_list, fit_product, sentences, shorten
from app.services.search import HybridSearch, Match, SearchOutcome
from app.services.text import tokens

ToolResult = Union[Dict[str, Any], Command]


def _error(code: str, message: str) -> dict[str, Any]:
    return {"status": "error", "error": code, "message": message}


def _no_such_id(product_id: str) -> str:
    return f"There is no product with id {product_id[:40]!r}."


def _departments(gateway: CatalogGateway) -> list[str]:
    """The catalog has both "Electrical" and "Electricals"; customers see one."""
    names = {p["category"] for p in gateway.all()}
    return sorted(n for n in names if n[:-1] not in names)


def _picked_another(messages: Any, product: dict[str, Any]) -> str:
    """When the customer answers with just "2", code reads the choice, not the model."""
    picked = receipts.id_picked_by_number(messages)
    if picked in (None, product["id"]):
        return ""
    return f"The customer picked the option with id {picked}. Use that product."


def _command(name: str, payload: dict[str, Any], tool_call_id: str, **update: Any) -> Command:
    message = ToolMessage(dump(payload), name=name, tool_call_id=tool_call_id)
    return Command(update={**update, "messages": [message]})


def _question(query: str, outcome: SearchOutcome) -> str:
    """The tool owns this question; the model only passes it on.

    One option left: suggest it, as a shop assistant would. Several close
    options: a suggestion would be a guess, so show how they differ instead.
    """
    asked, matches = query[:80], outcome.matches
    missing = matches[0].missing_numbers
    if len(matches) == 1:
        name = matches[0].product["name"]
        if missing:
            return f'I could not find "{asked}". The closest is {name}. Would that work?'
        return f'For "{asked}", I think you mean {name}. Is that right?'
    if missing:
        return f'I could not find "{asked}". Would one of these work?'
    return f'I have {len(matches)} that could be "{asked}". Which one fits?'


def _option(match: Match, stands_out: str = "") -> dict[str, Any]:
    product = match.product
    difference = {"difference": stands_out[:120]} if stands_out else {}
    return {
        "id": product["id"],
        "code": product["code"],
        "name": product["name"],
        "confidence": match.confidence,
        "price": replies.price_tag(product),
        "detail": shorten(sentences(product["description"])[0], 110),
        **difference,
    }


def _warnings(product: dict[str, Any], quantity: int) -> list[str]:
    stock, notes = product["stock"], []
    if stock is None:
        notes.append("Stock level is unknown.")
    elif stock == 0:
        notes.append("Out of stock right now.")
    elif quantity > stock:
        notes.append(f"Only {stock} in stock.")
    if product["price"] is None:
        notes.append("No price in the catalog, so it is not in the total.")
    return notes


def _without_added_words(
    search: HybridSearch, query: str, outcome: SearchOutcome, state: dict[str, Any]
) -> SearchOutcome:
    """Do not let a word the model added decide which product is picked.

    The customer types "cable gland pg16"; the model searches "brass cable
    gland pg16" and gets one confident answer to a question nobody asked. So
    the search runs again without the added words. If the same product no
    longer wins, the customer chooses.
    """
    added = set(receipts.words_not_said(state["messages"], query))
    if not added:
        return outcome
    own_words = " ".join(t for t in tokens(query) if t not in added)
    honest = search.search(own_words)
    if honest.status == "selected" and honest.matches[0].id == outcome.matches[0].id:
        return outcome
    if honest.status == "needs_clarification":
        return honest
    # Nothing of the customer's own wording is left, for example after a
    # translation. Show the best match and let them confirm it.
    return SearchOutcome("needs_clarification", outcome.matches, "words the customer did not use")


def build_tools(gateway: CatalogGateway, search: HybridSearch) -> list[BaseTool]:
    @tool
    async def search_products(
        query: str,
        state: Annotated[dict, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> ToolResult:
        """Find products by name, code or description.

        Args:
            query: the product in the customer's own words, without quantity.
        """
        # Embedding is blocking CPU work, so it leaves the event loop.
        outcome = await asyncio.to_thread(search.search, query)
        if outcome.status == "selected":
            outcome = await asyncio.to_thread(_without_added_words, search, query, outcome, state)
        if outcome.status == "selected":
            best = outcome.matches[0]
            product = best.product
            payload = fit_product(
                {"status": "selected", "confidence": best.confidence, "product": product}
            )
            return _command(
                "search_products", payload, tool_call_id, selected_product=product
            )
        if outcome.status == "needs_clarification":
            options = [
                _option(m, search.stands_out(m.id)) for m in outcome.matches
            ]
            payload = {
                "status": "needs_clarification",
                "question": _question(query, outcome),
                "options": options,
            }
            return _command(
                "search_products", fit_list(payload, "options"), tool_call_id, selected_product=None
            )
        return {
            "status": "not_found",
            "message": f'Nothing in the catalog matches "{query[:80]}".',
            # Not the "nearest" product: below the threshold that is noise, and a
            # customer who wants an office chair should not be offered a light.
            "categories": _departments(gateway),
        }

    @tool
    def get_product_details(
        product_id: str,
        state: Annotated[dict, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> ToolResult:
        """Show one product in full, after the customer has picked it.

        Args:
            product_id: the `id` from a search result, for example "P-0018".
        """
        try:
            product = gateway.get(product_id)
        except ProductNotFound:
            return _error("product_not_found", _no_such_id(product_id))
        if other := _picked_another(state["messages"], product):
            return _error("not_the_picked_option", other)
        payload = fit_product({"status": "ok", "product": product})
        return _command("get_product_details", payload, tool_call_id, selected_product=product)

    @tool
    def add_to_shortlist(
        product_id: str,
        quantity: int,
        state: Annotated[dict, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
        new_total: bool = False,
    ) -> ToolResult:
        """Add a product to the customer's shortlist, or correct one that is on it.

        Args:
            product_id: the `id` from a search result.
            quantity: how many the customer asked for; 1 if they gave no number.
            new_total: leave false to add. True only when the customer corrects the
                list ("make it 3, not 5", "remove it"): then `quantity` is the final
                number, and 0 removes the product.
        """
        def refuse(code: str, message: str) -> Command:
            line = receipts.ledger_line(state["messages"], product_id, quantity, refused=code)
            return _command("add_to_shortlist", _error(code, message), tool_call_id, ledger=[line])

        on_list = {i["id"]: i["quantity"] for i in state.get("shortlist") or []}
        if quantity < (0 if new_total else 1):
            return refuse("invalid_quantity", "Quantity must be a whole number of 1 or more.")
        try:
            product = gateway.get(product_id)
        except ProductNotFound:
            return refuse("product_not_found", _no_such_id(product_id))
        if other := _picked_another(state["messages"], product):
            return refuse("not_the_picked_option", other)
        if new_total and product["id"] not in on_list:
            return refuse("not_on_shortlist", "That product is not on the shortlist.")
        # An id can be real and still be the model's own idea. It counts only if
        # a search returned it or the customer typed it.
        if product["id"] not in receipts.shown_by_search(
            state["messages"]
        ) and not receipts.typed_by_customer(state["messages"], gateway.own_keys(product)):
            return refuse(
                "product_not_shown",
                "No search in this conversation returned this product. "
                "Search for what the customer asked for first.",
            )
        item = {k: product[k] for k in ("id", "code", "name", "price", "currency", "uom")}
        total = quantity if new_total else on_list.get(product["id"], 0) + quantity
        action = "added" if not new_total else "changed" if quantity else "removed"
        payload = {
            "status": action,
            "id": product["id"],
            "name": product["name"],
            **({"added": quantity} if action == "added" else {"now_on_list": total}),
            "warnings": _warnings(product, total) if total else [],
        }
        return _command(
            "add_to_shortlist",
            payload,
            tool_call_id,
            shortlist=[{**item, "quantity": quantity, "new_total": new_total}],
            ledger=[
                receipts.ledger_line(state["messages"], product["id"], quantity, action=action)
            ],
        )

    @tool
    def get_shortlist(state: Annotated[dict, InjectedState]) -> Dict[str, Any]:
        """Show everything on the customer's shortlist, with quantities and totals."""
        if receipts.adding_now(state["messages"]):
            return {
                "status": "retry",
                "message": "Products are being added in this same step. Call get_shortlist again now.",
            }
        items = state.get("shortlist") or []
        payload = {
            "status": "ok",
            "count": len(items),
            "totals": replies.totals(items),
            "without_price": [i["name"] for i in items if i["price"] is None],
            "items": [
                {k: i[k] for k in ("id", "name", "quantity", "uom", "price")}
                for i in reversed(items)  # newest first: a long list hides the oldest
            ],
        }
        return fit_list(payload, "items")

    return [search_products, get_product_details, add_to_shortlist, get_shortlist]
