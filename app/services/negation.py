"""What the customer does not want: "M12 bolt, not the galvanised one".

Neither half of the search understands "not": both find the word "galvanised"
and rank that bolt first. So the unwanted part is cut out of the query, and
products that have it are set aside. A product that says "without battery"
does not have a battery. The idea is from Merra et al. 2023, "Improving the
Relevance of Product Search for Queries with Negations"; these rules are a
small hand-written stand-in for their trained model.
"""

from __future__ import annotations

import re

from app.services.text import normalise, tokens

# "no 2 screwdriver" is a size, so "no" counts only before a word. "Not more
# than 56 inch" is a limit, not something the customer refuses.
_LIMIT = r"(?!\s+(?:more|less|longer|bigger|larger|smaller|over|under)\b)"
_CUE = re.compile(rf"\b(?:not|without|w/o|except|excluding|non|(?:is|are|do|does)n't|no(?=\s+[a-z])){_LIMIT}(?=[\s-])")
_END = re.compile(r"[,.;:!?()]|\b(?:and|but|just|only|with|for|please|which|what|if)\b")
_LACKS = re.compile(r"\b(?:[a-z]+[ -]free|anti-[a-z]+)\b")
_FILLER = frozenset(
    "a an and any at be can do for from get got had has have i if in is it like made make my need "
    "of on one ones or please sure that the this to type want when with you".split()
)
_MAX_WORDS = 3


def _stem(word: str) -> str:
    """Enough to join "vents" with "vented" and "galvanized" with "galvanised"."""
    word = word.replace("z", "s")
    return re.sub(r"(?:ies|ing|ed|es|s|y)$", "", word) if len(word) > 4 else word


def _split(text: str) -> tuple[str, list[list[str]]]:
    """The text without its negated parts, and the words of each part."""
    text, kept, parts = normalise(text).replace("\u2019", "'"), [], []
    while cue := _CUE.search(text):
        rest = text[cue.end() :]
        end = _END.search(rest)
        scope = rest[: end.start()] if end else rest
        if cue.group() == "non":  # "non galvanised bolt" refuses one word, not the bolt
            scope = re.match(r"[\s-]*\w*", rest).group()
        kept.append(text[: cue.start()])
        parts.append([t for t in tokens(scope) if t not in _FILLER][:_MAX_WORDS])
        text = rest[len(scope) :]
    return " ".join([*kept, text]), [p for p in parts if p]


def stems_it_has(text: str) -> frozenset[str]:
    """Words a product really has: "bare unit without battery" has no battery."""
    wanted, _ = _split(_LACKS.sub(" ", normalise(text)))
    return frozenset(_stem(t) for t in tokens(wanted))


def split_query(
    query: str, known: frozenset[str], names: frozenset[str] = frozenset()
) -> tuple[str, list[frozenset[str]]]:
    """The query to search for, and the word groups a product must not have.

    Words no product uses are ignored, so "without galvanised coating" still
    means galvanised. If no product word is left to look for, it was not a
    refusal: "I have not got a digital timer" is a request for one. `names` are
    the other names on the cards: in "hard hat without vents", "hard hat" is one.
    """
    wanted, parts = _split(query)
    groups = [frozenset(_stem(t) for t in part) & known for part in parts]
    groups = [g for g in groups if g]
    left = {_stem(t) for t in tokens(wanted) if t not in _FILLER} & (known | names)
    return (wanted, groups) if groups and left else (query, [])
