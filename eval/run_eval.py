"""Score the search the agent really uses. No API key, no chat model.

    python eval/run_eval.py                 print the report
    python eval/run_eval.py --no-cards      the same search without product cards
    python eval/run_eval.py --save after    also write eval/results/after.json
    python eval/run_eval.py --compare before after
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.services.factory import build_search  # noqa: E402
from app.services.search import HybridSearch, SearchOutcome  # noqa: E402

RESULTS = ROOT / "eval" / "results"


def score_supplied(search: HybridSearch) -> list[dict]:
    """The 20 supplied pairs: ranked first, and really shown first to the customer?

    These differ when the right product leads but scores too low to be offered.
    """
    rows = []
    for pair in json.loads((ROOT / "eval" / "queries.json").read_text(encoding="utf-8")):
        ranked = search.rank(pair["query"])
        outcome = search.search(pair["query"])
        position = next(i for i, m in enumerate(ranked, 1) if m.id == pair["expected_id"])
        rows.append(
            {
                "query": pair["query"],
                "expected": pair["expected_id"],
                "got": ranked[0].id,
                "top1": position == 1,
                "shown_first": position == 1 and outcome.status != "not_found",
                "position": position,
                "score": ranked[0].score,
                "gap": round(ranked[0].score - ranked[1].score, 3),
                "status": outcome.status,
                "confidently_wrong": outcome.status == "selected" and position != 1,
            }
        )
    return rows


def behaves(outcome: SearchOutcome, expect: str, ids: list[str]) -> bool:
    shown = [m.id for m in outcome.matches]
    return {
        "select": outcome.status == "selected" and shown[0] in ids,
        "clarify": outcome.status == "needs_clarification" and set(ids) <= set(shown),
        "not_select": outcome.status != "selected",
        "not_found": outcome.status == "not_found",
    }[expect]


def score_extra(search: HybridSearch) -> list[dict]:
    """Our own queries. Even rows tuned the thresholds, odd rows did not."""
    rows = []
    path = ROOT / "eval" / "extra_queries.json"
    for i, case in enumerate(json.loads(path.read_text(encoding="utf-8"))):
        outcome = search.search(case["query"])
        rows.append(
            {
                "query": case["query"],
                "expect": case["expect"],
                "status": outcome.status,
                "shown": [m.id for m in outcome.matches],
                "ok": behaves(outcome, case["expect"], case["ids"]),
                "confidently_wrong": outcome.status == "selected"
                and outcome.matches[0].id not in (case["ids"] if case["expect"] == "select" else []),
                "held_out": i % 2 == 1,
            }
        )
    return rows


def score_refusals(search: HybridSearch) -> str:
    """"Not the nylon one": is the refused product picked, with and without the rules?"""
    rows = json.loads((ROOT / "eval" / "refusals.json").read_text(encoding="utf-8"))
    refusals = [r for r in rows if "refused" in r]
    ordinary = [r for r in rows if "wanted" in r]
    normal, picked = search.config, {}
    for on in (False, True):
        search.config = replace(normal, read_refusals=on)
        outcomes = [(search.search(r["query"]), r["refused"]) for r in refusals]
        picked[on] = sum(o.status == "selected" and o.matches[0].id in ids for o, ids in outcomes)
    search.config = normal
    found = sum(
        bool(o.matches) and o.matches[0].id in r["wanted"]
        for r in ordinary
        for o in [search.search(r["query"])]
    )
    return (
        f"Refusals: the refused product was picked in {picked[True]}/{len(refusals)}"
        f" (without the rules {picked[False]}/{len(refusals)})\n"
        f"Ordinary sentences with \"not\" or \"no\": right product first in {found}/{len(ordinary)}"
    )


def report(supplied: list[dict], extra: list[dict]) -> str:
    count = lambda rows, key, value=True: sum(r[key] == value for r in rows)  # noqa: E731
    failing = [r for r in supplied if not r["shown_first"]]
    lines = [
        f"Supplied queries: top-1 {count(supplied, 'top1')}/{len(supplied)}"
        f" | shown first to the customer {count(supplied, 'shown_first')}/{len(supplied)}",
        f"  selected alone {count(supplied, 'status', 'selected')}"
        f" | asked {count(supplied, 'status', 'needs_clarification')}"
        f" | said not found {count(supplied, 'status', 'not_found')}"
        f" | confidently wrong {count(supplied, 'confidently_wrong')}",
        "  failing:" if failing else "  failing: none",
    ]
    lines += [
        f"    {r['query']!r}: expected {r['expected']} (ranked {r['position']}), got {r['got']}"
        f"{', but the customer is told it was not found' if r['top1'] else ''}"
        for r in failing
    ]
    for label, held_out in (("tuned on", False), ("held out", True)):
        rows = [r for r in extra if r["held_out"] is held_out]
        lines.append(
            f"Our queries, {label}: right behaviour {count(rows, 'ok')}/{len(rows)}"
            f" | confidently wrong {count(rows, 'confidently_wrong')}"
        )
        lines += [
            f"    {r['query']!r}: wanted {r['expect']}, got {r['status']} {r['shown'][:3]}"
            for r in rows
            if not r["ok"]
        ]
    return "\n".join(lines)


def compare(before: dict, after: dict) -> str:
    old = {r["query"]: r for r in before["supplied"]}
    lines = [
        f"{label}: " + " -> ".join(str(sum(r[key] for r in run["supplied"])) for run in (before, after))
        for label, key in (("top-1", "top1"), ("shown first to the customer", "shown_first"))
    ]
    for row in after["supplied"]:
        was = old[row["query"]]
        if (was["got"], was["status"]) != (row["got"], row["status"]):
            lines.append(
                f"  {row['query']!r}: {was['got']} {was['status']} -> {row['got']} {row['status']}"
                f" (expected {row['expected']})"
            )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--save", metavar="NAME")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--no-cards", action="store_true")
    args = parser.parse_args()
    if args.compare:
        runs = [json.loads((RESULTS / f"{n}.json").read_text(encoding="utf-8")) for n in args.compare]
        print(compare(*runs))
        return
    search = build_search(cards={} if args.no_cards else None)
    supplied, extra = score_supplied(search), score_extra(search)
    print(report(supplied, extra))
    print(score_refusals(search))
    if args.save:
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / f"{args.save}.json").write_text(
            json.dumps({"supplied": supplied, "extra": extra}, indent=1), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
