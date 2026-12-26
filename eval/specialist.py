"""An experiment, not part of the agent: ask a specialist instead of the customer.

    python eval/specialist.py       needs an API key, about 3 minutes on a free one

When the search is unsure it asks the customer. Here a second model call reads the
whole shelf of that department and decides: one product, "ask" or "none". The rule
was fixed before the first run: naming a product when several fit, or when the shop
does not have it, counts as WRONG.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Iterator, Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.services.factory import build_search  # noqa: E402
from app.services.gateway import CatalogGateway  # noqa: E402
from app.services.search import HybridSearch, SearchOutcome  # noqa: E402

PROMPT = """You are the specialist for {departments} in a hardware shop. Your shelf:
{shelf}

A customer said: "{query}"
If an experienced assistant would be sure which ONE product they mean, answer with its id only.
If two or more products fit and the customer has to choose, answer: ask
If nothing on the shelf is what they asked for, or not in that size, answer: none"""
SHOULD = {"select": "pick", "clarify": "ask", "not_select": "none", "not_found": "none"}


def unsure(search: HybridSearch) -> Iterator[tuple[str, str, list[str], SearchOutcome]]:
    """Our queries that end in a question, with what a good specialist should do."""
    supplied, extra = (
        json.loads((ROOT / "eval" / name).read_text(encoding="utf-8"))
        for name in ("queries.json", "extra_queries.json")
    )
    rows = [(q["query"], "pick", [q["expected_id"]]) for q in supplied]
    rows += [(q["query"], SHOULD[q["expect"]], q["ids"]) for q in extra]
    for query, should, ids in rows:
        outcome = search.search(query)
        if outcome.status == "needs_clarification":
            yield query, should, ids, outcome


def decide(model: Any, query: str, outcome: SearchOutcome, products: Sequence[dict]) -> str:
    departments = sorted({m.product["category"] for m in outcome.matches})
    shelf = "\n".join(
        f'{p["id"]} | {p["name"]} | {p["description"][:160]}'
        for p in products
        if p["category"] in departments
    )
    prompt = PROMPT.format(departments=" and ".join(departments), shelf=shelf, query=query)
    text = model.invoke(prompt).text
    ids = set(re.findall(r"P-\d{4}|\b\d{7}\b", text))
    if len(ids) == 1:
        return ids.pop()
    return "none" if "none" in text.lower() else "ask"


def judge(got: str, should: str, ids: Sequence[str]) -> str:
    if got == should or (should == "pick" and got in ids):
        return "right"
    return got if got in ("ask", "none") else "WRONG"


def main() -> None:
    from app.model import build_model

    model, gateway, rows = build_model(calls_per_minute=10), CatalogGateway(), []
    for query, should, ids, outcome in unsure(build_search(gateway)):
        got = decide(model, query, outcome, gateway.all())
        rows.append({"query": query, "should": should, "got": got, "result": judge(got, should, ids)})
        print(f'{rows[-1]["result"]:6} {got:8} {query}', flush=True)
    path = ROOT / "eval" / "results" / "specialist.json"
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for should in ("pick", "ask", "none"):
        part = [r["result"] for r in rows if r["should"] == should]
        print(f'should {should}: right {part.count("right")} of {len(part)}, WRONG {part.count("WRONG")}')


if __name__ == "__main__":
    main()
