"""What the agent remembers during one conversation."""

from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, Optional, Union

from langchain.agents import AgentState as BaseAgentState

ShortlistUpdate = Union[List[Dict[str, Any]], Dict[str, Any], None]


def replace_shortlist(items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """An update that swaps the whole list instead of adding to it."""
    return {"replace": True, "items": items or []}


def add_shortlist_items(
    current: Optional[List[Dict[str, Any]]], update: ShortlistUpdate
) -> List[Dict[str, Any]]:
    """Append new products and sum the quantity of ones already there.

    An item marked `new_total` is a correction: its quantity is the final one,
    and 0 takes the product off the list.

    Never changes `current` in place: LangGraph may still hold it in an
    earlier checkpoint.
    """
    if isinstance(update, dict) and update.get("replace"):
        current, update = [], update.get("items")
    merged = {item["id"]: dict(item) for item in current or []}
    for item in update or []:
        item = dict(item)
        is_total = item.pop("new_total", False)
        if item["id"] in merged and not is_total:
            merged[item["id"]]["quantity"] += item["quantity"]
        elif item["id"] in merged:
            merged[item["id"]]["quantity"] = item["quantity"]
        else:
            merged[item["id"]] = item
    return [item for item in merged.values() if item["quantity"] > 0]


def keep_last(_current: Any, update: Any) -> Any:
    """Two searches can finish in the same step; without a rule that raises."""
    return update


class AgentState(BaseAgentState):
    # `messages` and its add_messages reducer come from the LangChain base.
    selected_product: Annotated[Optional[Dict[str, Any]], keep_last]
    shortlist: Annotated[Optional[List[Dict[str, Any]]], add_shortlist_items]
    # Like the log of a cash drawer: every attempt to change the shortlist,
    # allowed or refused, with the time and the customer's own words. Lines are
    # only ever appended.
    ledger: Annotated[List[Dict[str, Any]], operator.add]
