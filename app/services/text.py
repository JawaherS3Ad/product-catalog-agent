"""Text clean-up shared by the index and by incoming queries.

The catalog mixes hyphens with en-dashes, upper with lower case and "2.5mm"
with "2.5 sq mm". Both sides go through the same functions, so a difference in
typing never becomes a difference in meaning. The catalog file is not changed.
"""

from __future__ import annotations

import re
import unicodedata

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-")
_PIECE = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+")
_UNITS = {
    "a": "a", "amp": "a", "amps": "a", "ma": "ma", "ka": "ka", "v": "v", "volt": "v", "volts": "v",
    "w": "w", "watt": "w", "watts": "w", "mm": "mm", "cm": "cm", "m": "m", "metre": "m",
    "metres": "m", "meter": "m", "meters": "m", "in": "in", "inch": "in", "inches": "in",
    "ml": "ml", "kg": "kg", "ah": "ah", "nm": "nm",
}  # fmt: skip
_MEASURE = re.compile(r"(\d+(?:\.\d+)?)(?:\s*sq)?\s*([a-z]*)")


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_DASHES)
    return " ".join(text.casefold().split())


def compact(text: str) -> str:
    """Letters and digits only: "WD-40/400ML" -> "wd40400ml"."""
    return "".join(ch for ch in normalise(text) if ch.isalnum())


def _number(text: str) -> str:
    """Give "6", "6.0" and "06" one spelling."""
    return f"{float(text):g}"


def tokens(text: str) -> list[str]:
    """Words and numbers, split from each other: "M12x50" -> m, 12, x, 50."""
    return [
        _number(piece) if piece[0].isdigit() else piece
        for piece in _PIECE.findall(normalise(text))
    ]


def measures(text: str) -> set[tuple[str, str]]:
    """Numbers with their unit: "63 amp" -> ("63", "a"). No unit gives ""."""
    return {(_number(n), _UNITS.get(unit, "")) for n, unit in _MEASURE.findall(normalise(text))}


def numbers(text: str) -> set[str]:
    return {number for number, _ in measures(text)}
