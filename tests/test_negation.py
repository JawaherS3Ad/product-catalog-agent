"""What the customer refuses must not be what they are offered."""

import pytest

from app.services.factory import build_search


@pytest.fixture(scope="module")
def search():
    return build_search()


@pytest.mark.parametrize(
    "query, wanted",
    [
        ("m12 bolt, not the galvanised one", "P-0001"),
        ("non galvanised m12 hex bolt", "P-0001"),
        ("cable gland pg16 not nylon", "P-0018"),
        ("mcb 63a not curve c", "P-0023"),
        ("2 gang socket that isn't metal clad", "P-0030"),
        ("anything except nylon for a pg16 cable gland", "P-0018"),
        # The row itself says "without battery", so it has none.
        ("18v drill w/o battery", "P-0044"),
        ("nitrile gloves without powder", "P-0050"),
        # "Hard hat" and "zip tie" are only on the cards.
        ("hard hat without vents", "P-0048"),
        ("site helmet that isn't vented", "P-0048"),
    ],
)
def test_the_refused_product_is_not_offered(search, query, wanted):
    outcome = search.search(query)
    assert (outcome.status, [m.id for m in outcome.matches]) == ("selected", [wanted])


@pytest.mark.parametrize(
    "query, wanted",
    [
        ("not sure which ceiling fan i need", "P-0034"),
        ("ceiling fan not more than 56 inch", "P-0034"),
        ("no 2 phillips screwdriver", "P-0040"),
        ("ceiling fan, if not in stock no problem", "P-0034"),
        ("i can't find an m12 bolt", "P-0001"),
        ("i have not got a digital timer", "P-0036"),
        ("no safety helmet at home, need one", "P-0048"),
    ],
)
def test_not_every_not_is_a_refusal(search, query, wanted):
    assert search.search(query).matches[0].id == wanted
