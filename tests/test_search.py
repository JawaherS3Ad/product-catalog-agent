"""Search rules that the evaluation set does not cover."""

import pytest

from app.services.factory import build_search


@pytest.fixture(scope="module")
def search():
    return build_search(cards={})


@pytest.mark.parametrize("query", ["rccb 30a", "cable tie 100mm", "gate valve 16mm"])
def test_a_size_is_compared_with_its_unit(search, query):
    """The RCCB is 40A with 30mA sensitivity: "30a" must not count as found."""
    outcome = search.search(query)
    assert outcome.status == "needs_clarification"
    assert outcome.matches[0].missing_numbers


def test_a_code_typed_with_spaces_is_still_that_code(search):
    outcome = search.search("cbl pvc 25")
    assert (outcome.status, outcome.matches[0].id) == ("selected", "P-0011")


@pytest.mark.parametrize("query", ["P-0018", "0090012"])
def test_a_full_id_selects(search, query):
    outcome = search.search(query)
    assert (outcome.status, outcome.matches[0].id) == ("selected", query)


def test_nothing_in_common_offers_no_random_products(search):
    outcome = search.search("safty helmut")
    assert outcome.status == "not_found" and not outcome.matches


def test_one_shared_word_is_not_enough():
    outcome = build_search().search("office chair")  # a card says "office light"
    assert outcome.status == "not_found"


def test_every_result_carries_its_confidence(chat):
    c = chat([("search_products", {"query": "cable gland pg16"})])
    c.say("cable gland pg16")
    shown = [o["confidence"] for o in c.results[0]["options"]]
    assert shown == sorted(shown, reverse=True) and all(0 < s <= 1 for s in shown)
    c = chat([("search_products", {"query": "TORQMAX"})], "Found it.")
    c.say("TORQMAX")
    assert c.results[0]["confidence"] == 1


def test_one_option_is_suggested_and_several_are_compared(chat):
    c = chat([("search_products", {"query": "weathrproof enclosure"})])
    c.say("weathrproof enclosure")
    assert "I think you mean Weatherproof Enclosure IP65" in c.results[0]["question"]
    c = chat([("search_products", {"query": "cable gland pg16"})])
    c.say("cable gland pg16")
    assert c.results[0]["question"].startswith("I have 2 that could be")
