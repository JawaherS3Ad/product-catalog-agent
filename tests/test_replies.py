"""The customer sees every fact of the turn, written by code."""

import json
import re
from pathlib import Path

import pytest
from langchain_core.messages import HumanMessage, ToolMessage

from app.services import replies

DETAILS, SEARCH, ADD, SHOW = "get_product_details", "search_products", "add_to_shortlist", "get_shortlist"
DEMOS = sorted((Path(__file__).resolve().parent.parent / "demo").glob("[0-9]*.md"))


def test_a_question_does_not_hide_what_was_added(chat):
    c = chat(
        [(SEARCH, {"query": "P-0009"})],
        [(ADD, {"product_id": "P-0009", "quantity": 5})],
        [(SEARCH, {"query": "cable gland pg16"})],
    )
    reply = c.say("add 5 of P-0009 and 3 cable gland pg16")
    assert reply.startswith("Added 5 x Hex Bolt M16 x 80mm.")
    assert "Total: 20.50 MYR" in reply and "Which one fits?" in reply


def test_a_question_does_not_hide_what_was_found(chat):
    c = chat([(SEARCH, {"query": "P-0009"}), (SEARCH, {"query": "cable gland pg16"})])
    reply = c.say("P-0009 and a cable gland pg16")
    assert "Found: Hex Bolt M16 x 80mm (FST-HB-M16X80). 4.10 MYR per PCS." in reply


def test_options_show_the_price_and_one_run_of_numbers(chat):
    c = chat([(SEARCH, {"query": "cable gland pg16"}), (SEARCH, {"query": "led panel"})])
    reply = c.say("cable gland pg16 and an led panel")
    assert "1.55 MYR per PCS" in reply
    assert re.findall(r"^(\d)\.", reply, re.M) == ["1", "2", "3", "4"]


def test_showing_the_list_adds_the_total_and_the_unit(chat):
    c = chat(
        [(SEARCH, {"query": "CBL-PVC-25-TE"})],
        [(ADD, {"product_id": "P-0012", "quantity": 10})],
        "Added.",
        [(SHOW, {})],
        "Here is your list:\n- 10 x PVC Cable 2.5mm Twin Earth",
    )
    c.say("10 of CBL-PVC-25-TE")
    assert c.say("show my list") == (
        "Here is your list:\n\nYour shortlist:\n"
        "- 10 MTR x PVC Cable 2.5mm Twin Earth (CBL-PVC-25-TE)\nTotal: 24.00 MYR"
    )


@pytest.mark.parametrize("answer", ["2", "option 2", "2."])
@pytest.mark.parametrize("tool, extra", [(DETAILS, {}), (ADD, {"quantity": 1})])
def test_a_bare_number_is_read_by_code(chat, answer, tool, extra):
    c = chat(
        [(SEARCH, {"query": "cable gland pg16"})],
        [(tool, {"product_id": "P-0018", **extra})],  # the model picks option 1
        [(tool, {"product_id": "P-0017", **extra})],
        "The nylon one.",
    )
    c.say("cable gland pg16")
    c.say(answer)
    assert c.results[0]["error"] == "not_the_picked_option"
    assert c.results[1]["status"] in ("ok", "added")


def test_a_number_is_not_a_pick_when_nothing_was_numbered(chat):
    c = chat(
        [(SEARCH, {"query": "ceiling fan"})],
        "One Ceiling Fan 56 inch. How many?",
        [(ADD, {"product_id": "P-0034", "quantity": 2})],
        "Added.",
    )
    c.say("ceiling fan")
    c.say("2")
    assert c.shortlist == {"P-0034": 2}


@pytest.mark.parametrize("path", DEMOS, ids=lambda p: p.stem)
def test_every_code_in_the_demo_replies_is_real(gateway, path):
    codes = {p["code"] for p in gateway.all()}
    replies = re.findall(r"\*\*Agent:\*\* (.*?)(?=\n\*\*Customer|\n- calls|\n## Ledger)", path.read_text(), re.S)
    written = {code for r in replies for code in re.findall(r"\(([A-Z0-9]+(?:[-/][A-Z0-9]+)+)\)", r)}
    assert written <= codes, json.dumps(sorted(written - codes))
    assert all(r.count("Total:") <= 1 and r.count("Your shortlist") <= 1 for r in replies)


def test_a_total_the_model_wrote_is_removed(chat):
    c = chat(
        [(SEARCH, {"query": "ceiling fan"})],
        [(ADD, {"product_id": "P-0034", "quantity": 2})],
        "Added 2 fans.\n\nTotal: 9999.00 MYR",
    )
    reply = c.say("add 2 ceiling fans")
    assert "9999" not in reply and reply.count("Total:") == 1


def test_one_department_is_not_offered_twice(chat):
    c = chat([(SEARCH, {"query": "office chairs"})], "Sorry, no.")
    c.say("office chairs")
    assert "Electricals" not in c.results[0]["categories"]
    assert "Electrical" in c.results[0]["categories"]


def test_a_bare_number_works_when_two_products_share_a_code(chat):
    c = chat(
        [(SEARCH, {"query": "2 gang socket"})],
        [(DETAILS, {"product_id": "P-0030"})],
        [(DETAILS, {"product_id": "P-0031"})],
        "The other one.",
    )
    c.say("2 gang socket")
    options = [o["id"] for o in c.results[0]["options"]]
    assert set(options) == {"P-0030", "P-0031"}
    c.say(str(options.index("P-0031") + 1))
    assert [r.get("error", r["status"]) for r in c.results] == ["not_the_picked_option", "ok"]


@pytest.mark.parametrize(
    "said, kept",
    [
        ("We have it (code: LED-PAN-36). Add it?", "We have it. Add it?"),
        ("We have it (LED-PAN-36). Add it?", "We have it. Add it?"),
        ("The LED-PAN-36 is brighter. Add the 18W one?", "Add the 18W one?"),
        ("Take the LED-PAN-36.", "I do not have that product code in the catalog."),
        ("The LMP-LED-18W (code: LMP-LED-18W) fits.", "The LMP-LED-18W (code: LMP-LED-18W) fits."),
        ("A strong tie (heavy-duty).", "A strong tie (heavy-duty)."),
        ("It blocks UV-C light, 10-20 mm.", "It blocks UV-C light, 10-20 mm."),
    ],
)
def test_an_invented_code_is_removed_in_any_form(said, kept):
    seen = [HumanMessage("led panel"), ToolMessage('{"code": "LMP-LED-18W"}', tool_call_id="1")]
    assert replies.without_unknown_codes(said, seen) == kept


def test_every_real_code_survives(gateway):
    for p in gateway.all():
        seen = [ToolMessage(json.dumps(p, ensure_ascii=False), tool_call_id="1")]
        for code in {p["code"].strip(), p["code"].strip().upper()}:
            said = f'I added it ({code}). The {code} is in stock.'
            assert replies.without_unknown_codes(said, seen) == said
