"""The shortlist reducer and the 2,000 character limit."""

import json
from typing import Annotated, Any, Optional, TypedDict

import pytest
from langchain_core.messages import ToolMessage
from langgraph.errors import InvalidUpdateError
from langgraph.graph import END, START, StateGraph

from app.services.payload import LIMIT, dump, fit_list, fit_product
from app.state import add_shortlist_items, replace_shortlist

A3, A5, B1 = ({"id": i, "quantity": q} for i, q in (("A", 3), ("A", 5), ("B", 1)))


def test_same_product_sums_and_new_product_appends():
    assert add_shortlist_items([A5], [A3, B1]) == [{"id": "A", "quantity": 8}, B1]


def test_duplicates_inside_the_first_update_are_summed():
    assert add_shortlist_items(None, [A5, A3]) == [{"id": "A", "quantity": 8}]


def test_replace_clears_or_resets():
    assert add_shortlist_items([A5, B1], replace_shortlist()) == []
    assert add_shortlist_items([A5, B1], replace_shortlist([A3])) == [A3]


def test_the_earlier_list_is_not_changed():
    before = [dict(A5)]
    add_shortlist_items(before, [A3])
    assert before == [A5]


def test_why_the_list_must_exist_from_the_start():
    """LangGraph keeps the first update to an Optional channel without the reducer."""

    class Plain(TypedDict):
        shortlist: Annotated[Optional[list], add_shortlist_items]

    graph = StateGraph(Plain)
    graph.add_node("add", lambda _: {"shortlist": [A5, A3]})
    graph.add_edge(START, "add")
    graph.add_edge("add", END)
    app = graph.compile()
    assert app.invoke({})["shortlist"] == [A5, A3]
    assert app.invoke({"shortlist": []})["shortlist"] == [{"id": "A", "quantity": 8}]


def test_why_selected_product_needs_a_rule():
    class Plain(TypedDict):
        selected_product: Optional[dict[str, Any]]

    graph = StateGraph(Plain)
    for name in "ab":
        graph.add_node(name, lambda _: {"selected_product": A5})
        graph.add_edge(START, name)
        graph.add_edge(name, END)
    with pytest.raises(InvalidUpdateError):
        graph.compile().invoke({"selected_product": None})


def test_replace_works_once_the_list_exists(chat):
    c = chat("Hello.", "Hello again.")
    c.agent.update_state(c.config, {"shortlist": []})
    c.agent.update_state(c.config, {"shortlist": replace_shortlist()})
    c.say("hi")
    assert c.state["shortlist"] == []


def test_every_product_fits_the_limit(gateway):
    for product in gateway.all():
        assert len(dump(fit_product({"status": "selected", "product": product}))) <= LIMIT


def test_the_long_row_loses_repeats_but_keeps_its_safety_warning(gateway):
    result = fit_product({"status": "ok", "product": gateway.get("P-0061")})
    text = result["product"]["description"]
    assert "Do not use as a throttling device" in text
    assert text.count("Handwheel is ductile iron") == 1
    assert "repeated" in result["description_shortened"]
    assert gateway.get("P-0061")["description"].count("Handwheel is ductile iron") == 2


def test_a_long_shortlist_says_what_is_hidden():
    rows = [{"id": f"P-{n:04}", "name": "x" * 60, "quantity": 1} for n in range(63)]
    result = fit_list({"count": 63, "items": rows}, "items")
    assert len(dump(result)) <= LIMIT and result["count"] == 63
    assert result["not_shown"].startswith(str(63 - len(result["items"])))


@pytest.mark.parametrize("query", ["cable", "bolt", "led panel 60w", "x" * 5000, "office chair"])
def test_the_text_the_model_receives_is_within_the_limit(chat, query):
    c = chat([("search_products", {"query": query})], "ok")
    c.say(query)
    sent = [m for m in c.state["messages"] if isinstance(m, ToolMessage)]
    assert sent and all(len(m.text) <= LIMIT for m in sent)
    assert json.loads(sent[0].text)["status"] in {"selected", "needs_clarification", "not_found"}


def test_a_very_long_id_does_not_break_the_limit(chat):
    c = chat([("add_to_shortlist", {"product_id": "x" * 3000, "quantity": 1})], "ok")
    c.say("add it")
    assert len(json.dumps(c.results[0])) < LIMIT


def test_stock_and_price_warnings(chat):
    c = chat([("add_to_shortlist", {"product_id": "P-0053", "quantity": 80})], "Added.")
    c.say("add 80 of P-0053")
    assert c.results[0]["warnings"] == [
        "Only 75 in stock.",
        "No price in the catalog, so it is not in the total.",
    ]


def test_five_options_with_long_cards_still_fit(chat, gateway):
    from app.services.factory import build_search

    cards = {p["id"]: {"also_called": [], "stands_out": "w" * 300} for p in gateway.all()}
    c = chat([("search_products", {"query": "cable"})], search=build_search(gateway, cards=cards))
    c.say("cable")
    assert len(c.results[0]["options"]) == 5
