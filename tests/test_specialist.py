"""The experiment in eval/specialist.py must score a careless specialist as wrong."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

from specialist import decide, judge  # noqa: E402


@pytest.mark.parametrize(
    "answer, should, ids, result",
    [
        ("P-0007", "pick", ["P-0007"], "right"),
        ("P-0009", "pick", ["P-0007"], "WRONG"),
        ("ask", "ask", ["P-0017", "P-0018"], "right"),
        ("P-0017", "ask", ["P-0017", "P-0018"], "WRONG"),
        ("P-0053", "none", ["P-0053"], "WRONG"),
        ("none", "none", [], "right"),
        ("P-0017 or P-0018", "ask", [], "right"),
    ],
)
def test_the_scoring_rule(search, gateway, answer, should, ids, result):
    model = SimpleNamespace(invoke=lambda prompt: SimpleNamespace(text=answer))
    outcome = search.search("cable gland pg16")
    assert judge(decide(model, "cable gland pg16", outcome, gateway.all()), should, ids) == result
