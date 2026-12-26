"""The only place that touches the supplied `CatalogService`.

What it guards against, each proven in tests/test_catalog_findings.py:
rows come back live, so they are copied here; codes carry stray spaces, so
they are trimmed; `category=` is ignored, so nothing here relies on it.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.services.text import normalise
from catalog import CatalogService, ProductNotFound

__all__ = ["CatalogGateway", "ProductNotFound"]


class CatalogGateway:
    def __init__(self, service: CatalogService | None = None):
        self._service = service or CatalogService()
        self._code_uses = Counter(normalise(p["code"]) for p in self.all())

    def get(self, product_id: str) -> dict[str, Any]:
        """One product. Raises ProductNotFound."""
        return self._clean(self._service.get_product(product_id.strip()))

    def all(self) -> list[dict[str, Any]]:
        return [self._clean(row) for row in self._service.all_products()]

    def own_keys(self, product: dict[str, Any]) -> list[str]:
        """What identifies this product alone. Two pairs of rows share a code."""
        shared = self._code_uses[normalise(product["code"])] > 1
        return [product["id"]] if shared else [product["id"], product["code"]]

    @staticmethod
    def _clean(row: dict[str, Any]) -> dict[str, Any]:
        return {**row, "code": row["code"].strip()}
