"""What the supplied catalog really does, proven by running it.

Each test pins one behaviour that our own code has to work around. If the
service is ever fixed upstream, the matching test fails and tells us the
workaround can go.
"""

import asyncio
import hashlib
import json
import time
from collections import Counter
from pathlib import Path

import pytest

from catalog import CatalogService, ProductNotFound

ROOT = Path(__file__).resolve().parent.parent
KIT_SHA256 = {
    "catalog/service.py": "1142959800d7f015db721505770db2dbb8e59cd422cea52d8b5edba15459e734",
    "data/products.json": "9ca80e1e5c48bff839866b343a9400f66f459ae2481be95f865cb787fa2cbde1",
    "eval/queries.json": "cb54994c9569b52b6e97a3aa3df9f58d5873fde0a37477b156586158effe3ea0",
}


@pytest.fixture()
def svc():
    return CatalogService()


@pytest.mark.parametrize("path, digest", KIT_SHA256.items())
def test_supplied_files_are_untouched(path, digest):
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest


# -- the service does not do what its signature says ------------------------


def test_category_argument_is_ignored(svc):
    hits = svc.search("cable", category="Plumbing", limit=50)
    assert hits == svc.search("cable", limit=50)
    assert {h["category"] for h in hits} != {"Plumbing"}


def test_legacy_paging_repeats_the_last_page_instead_of_ending():
    legacy = CatalogService(page_mode="legacy")
    total = len(legacy.search("cable", limit=100))
    past_the_end = legacy.search("cable", limit=5, offset=total + 50)
    assert past_the_end, "a loop that waits for an empty page never stops"
    assert CatalogService().search("cable", limit=5, offset=total + 50) == []


def test_legacy_paging_snaps_the_offset_to_a_page_start():
    legacy = CatalogService(page_mode="legacy")
    assert legacy.search("cable", limit=5, offset=3) == legacy.search("cable", limit=5)


def test_get_product_hands_out_the_live_row(svc):
    row = svc.get_product("P-0001")
    original = row["price"]
    row["price"] = 0
    assert svc.get_product("P-0001")["price"] == 0 != original


def test_search_async_blocks_the_event_loop(svc, monkeypatch):
    """It awaits sleep(0) and then runs the blocking search on the loop."""
    monkeypatch.setattr(svc, "search", lambda *a, **k: time.sleep(0.05) or [])

    async def longest_gap():
        gaps, stop = [], False

        async def heartbeat():
            last = time.perf_counter()
            while not stop:
                await asyncio.sleep(0.001)
                now = time.perf_counter()
                gaps.append(now - last)
                last = now

        beat = asyncio.create_task(heartbeat())
        await asyncio.sleep(0.005)
        await svc.search_async("cable")
        await asyncio.sleep(0.005)
        stop = True
        await beat
        return max(gaps)

    assert asyncio.run(longest_gap()) >= 0.045


def test_product_ids_are_not_searchable(svc):
    assert "P-0018" not in [h["id"] for h in svc.search("P-0018", limit=100)]


def test_a_full_stop_glues_itself_to_the_last_word(svc):
    ids = [h["id"] for h in svc.search("nickel", limit=100)]
    assert "P-0018" in ids
    assert "P-0018" not in [h["id"] for h in svc.search("ip68", limit=100)]


def test_ids_need_their_leading_zeros(svc):
    assert svc.get_product("0090012")["name"] == "Copper Busbar 100A"
    with pytest.raises(ProductNotFound):
        svc.get_product("90012")


# -- the data is a real export, with real problems --------------------------


def test_catalog_size(svc):
    assert (len(svc.all_products()), len(svc.list_categories())) == (63, 10)


def test_one_category_is_spelled_two_ways(svc):
    assert {"Electrical", "Electricals"} <= set(svc.list_categories())


def test_codes_that_look_equal_but_are_not(svc):
    dash, en_dash = (svc.get_product(i)["code"] for i in ("P-0023", "P-0024"))
    assert dash != en_dash and dash == en_dash.replace("\u2013", "-")
    upper, lower = (svc.get_product(i)["code"] for i in ("P-0030", "P-0031"))
    assert upper != lower and upper.lower() == lower.lower()


def test_code_with_a_trailing_space(svc):
    assert svc.get_product("P-0011")["code"] == "CBL-PVC-25 "


def test_two_different_products_share_one_name(svc):
    names = Counter(p["name"] for p in svc.all_products())
    assert [n for n, c in names.items() if c > 1] == ["Cable Gland PG16"]


def test_name_and_code_are_swapped_on_one_row(svc):
    row = svc.get_product("P-0055")
    assert (row["name"], row["code"]) == ("WD-40/400ML", "Multi Purpose Lubricant Spray")


def test_torqmax_is_a_name_on_one_row_and_a_code_on_another(svc):
    assert svc.get_product("P-0042")["name"] == svc.get_product("P-0043")["code"] == "TORQMAX"


def test_missing_prices_and_stock(svc):
    rows = svc.all_products()
    assert [p["id"] for p in rows if p["price"] is None] == ["P-0053", "0090012"]
    assert [p["id"] for p in rows if p["stock"] is None] == ["P-0008"]
    assert [p["id"] for p in rows if p["stock"] == 0] == ["P-0028"]


def test_one_row_alone_breaks_the_2000_character_limit(svc):
    over = [p["id"] for p in svc.all_products() if len(json.dumps(p)) > 2000]
    assert over == ["P-0061"]
