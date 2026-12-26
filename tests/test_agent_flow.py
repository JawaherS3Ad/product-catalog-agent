"""The normal path, from the first question to the finished shortlist."""

from __future__ import annotations

import pytest

SEARCH, DETAILS, ADD, SHOW = "search_products", "get_product_details", "add_to_shortlist", "get_shortlist"


def test_clear_query_selects_and_updates_state(chat):
    c = chat([(SEARCH, {"query": "TORQMAX"})], "Found it.")
    c.say("do you have TORQMAX")
    assert c.results[0]["status"] == "selected"
    assert c.state["selected_product"]["id"] == "P-0043"


def test_ask_pick_add_and_show(chat):
    c = chat(
        [(SEARCH, {"query": "cable gland pg16"})],
        [(DETAILS, {"product_id": "P-0018"})],
        "Brass gland, nickel plated.",
        [(ADD, {"product_id": "P-0018", "quantity": 5})],
        "Added 5.",
        [(ADD, {"product_id": "P-0018", "quantity": 3})],
        "Added 3 more.",
        [(SHOW, {})],
        "You have 8.",
    )
    c.say("cable gland pg16")
    assert c.results[0]["status"] == "needs_clarification"
    assert {o["id"] for o in c.results[0]["options"]} == {"P-0017", "P-0018"}
    if c.model.calls == 2:  # without the middleware the model is asked again
        raise AssertionError("the model was called after the tool had already asked")
    c.say("the brass one")
    assert c.state["selected_product"]["id"] == "P-0018"
    c.say("add 5 of them")
    c.say("3 more please")
    c.say("show my shortlist")
    assert c.shortlist == {"P-0018": 8}
    assert c.results[0]["totals"] == {"MYR": 12.4}


def test_two_products_added_in_one_message(chat):
    c = chat(
        [(SEARCH, {"query": "m16 hex bolt"}), (SEARCH, {"query": "ceiling fan"})],
        [(ADD, {"product_id": "P-0009", "quantity": 5}), (ADD, {"product_id": "P-0034", "quantity": 3})],
        "Both added.",
    )
    c.say("add 5 m16 hex bolt and 3 ceiling fan")
    assert c.shortlist == {"P-0009": 5, "P-0034": 3}


def test_pick_by_number_then_add_one(chat):
    c = chat(
        [(SEARCH, {"query": "cordless drill 18v"})],
        [(DETAILS, {"product_id": "P-0047"})],
        "That is the kit.",
        [(ADD, {"product_id": "P-0047", "quantity": 1})],
        "Added.",
    )
    c.say("cordless drill 18v")
    c.say("2")
    c.say("add it")
    assert c.shortlist == {"P-0047": 1}


@pytest.mark.parametrize("line, quantity", [("fifteen please", 15), ("half a dozen", 6), ("1,000", 1000), ("2", 2)])
def test_quantities_are_left_to_the_model(chat, line, quantity):
    c = chat([(SEARCH, {"query": "ceiling fan"})], "How many?", [(ADD, {"product_id": "P-0034", "quantity": quantity})], "Ok.")
    c.say("ceiling fan")
    c.say(line)
    assert c.shortlist == {"P-0034": quantity}


def test_unknown_product_and_bad_quantity_are_reported(chat):
    c = chat(
        [(ADD, {"product_id": "P-9999", "quantity": 1})],
        "No such product.",
        [(SEARCH, {"query": "ceiling fan"})],
        [(ADD, {"product_id": "P-0034", "quantity": -2})],
        "That quantity does not work.",
    )
    c.say("add P-9999")
    assert c.results[0]["error"] == "product_not_found"
    c.say("add -2 ceiling fan")
    assert c.results[-1]["error"] == "invalid_quantity"
    assert c.shortlist == {}


def test_the_ledger_keeps_every_attempt_with_the_customers_words(chat):
    c = chat(
        [(SEARCH, {"query": "ceiling fan"})],
        [(ADD, {"product_id": "P-0027", "quantity": 10})],
        "How many?",
        [(ADD, {"product_id": "P-0034", "quantity": 2})],
        "Added 2.",
    )
    c.say("add a ceiling fan")
    c.say("2 please")
    lines = c.state["ledger"]
    assert [(l["action"], l["quantity"], l["customer_said"]) for l in lines] == [
        ("refused", 10, "add a ceiling fan"),
        ("added", 2, "2 please"),
    ]
    assert lines[0]["reason"] == "product_not_shown"
    assert all(l["at"].endswith("+00:00") for l in lines)


def test_the_customer_can_correct_and_remove(chat):
    c = chat(
        [(SEARCH, {"query": "ceiling fan"})],
        [(ADD, {"product_id": "P-0034", "quantity": 5})],
        "Added 5.",
        [(ADD, {"product_id": "P-0034", "quantity": 3, "new_total": True})],
        "Changed to 3.",
        [(ADD, {"product_id": "P-0034", "quantity": 0, "new_total": True})],
        "Removed.",
    )
    c.say("add 5 ceiling fans")
    assert "3 x Ceiling Fan" in c.say("sorry, make it 3 not 5")
    assert c.shortlist == {"P-0034": 3}
    assert "Your shortlist is empty." in c.say("remove them")
    assert [line["action"] for line in c.state["ledger"]] == ["added", "changed", "removed"]


def test_only_a_product_on_the_list_can_be_corrected(chat):
    c = chat(
        [(SEARCH, {"query": "ceiling fan"})],
        [(ADD, {"product_id": "P-0034", "quantity": 0, "new_total": True})],
        "It is not on your list.",
    )
    c.say("remove the ceiling fan")
    assert c.results[-1]["error"] == "not_on_shortlist"


def test_a_code_the_model_made_up_is_removed(chat):
    c = chat(
        [(SEARCH, {"query": "office chairs"})],
        "We have no chairs. We do have LED Panel Light 36W (LED-PAN-36).",
    )
    reply = c.say("do you sell office chairs?")
    assert "LED-PAN-36" not in reply
    assert "closest" not in c.results[-1] and c.results[-1]["categories"]


def test_a_real_code_stays(chat):
    c = chat([(SEARCH, {"query": "ceiling fan"})], "Ceiling Fan 56 inch (FAN-CEIL-56) is 240 MYR.")
    assert "(FAN-CEIL-56)" in c.say("ceiling fan price")


def test_the_shortlist_is_printed_once_and_from_the_state(chat):
    c = chat(
        [(SEARCH, {"query": "ceiling fan"})],
        [(ADD, {"product_id": "P-0034", "quantity": 2})],
        "Added.\n\nYour shortlist:\n- 9 x Ceiling Fan 56 inch\n- 1 x Gold Bar",
    )
    reply = c.say("add 2 ceiling fans")
    assert reply == (
        "Added.\n\nYour shortlist: 2 x Ceiling Fan 56 inch (FAN-CEIL-56)\nTotal: 480.00 MYR"
    )


def test_a_silent_model_still_answers(chat):
    c = chat(
        [(SEARCH, {"query": "ceiling fan"})],
        [(ADD, {"product_id": "P-0034", "quantity": 2})],
        "",
    )
    assert c.say("add 2 ceiling fans").startswith("Added 2 x Ceiling Fan 56 inch.")
