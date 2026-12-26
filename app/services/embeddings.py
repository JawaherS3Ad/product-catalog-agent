"""Local sentence embeddings, so searching needs no API key."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol, Sequence

import numpy as np

# The default transfer hangs behind some proxies; plain HTTPS does not. Has to
# be set before huggingface_hub is imported.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

MODEL_NAME = "BAAI/bge-small-en-v1.5"
# The ONNX build is pinned to one commit, so every machine scores with the
# same weights. A different file would move every threshold in search.py.
MODEL_REPO = "Qdrant/bge-small-en-v1.5-onnx-Q"
MODEL_REVISION = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache" / "models"


class Embedder(Protocol):
    def __call__(self, texts: Sequence[str]) -> np.ndarray:
        """Return one unit-length row per text."""


def _model_path() -> str:
    """Use the cached copy when there is one, otherwise fetch it (66 MB)."""
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    wanted = {
        "repo_id": MODEL_REPO,
        "revision": MODEL_REVISION,
        "cache_dir": str(CACHE_DIR),
        "allow_patterns": ["*.json", "*.onnx", "vocab.txt"],
    }
    try:
        return snapshot_download(**wanted, local_files_only=True)
    except LocalEntryNotFoundError:
        return snapshot_download(**wanted)


class LocalEmbedder:
    """bge-small through ONNX: small enough to run on a laptop CPU."""

    def __init__(self) -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(MODEL_NAME, specific_model_path=_model_path())

    def __call__(self, texts: Sequence[str]) -> np.ndarray:
        rows = np.array(list(self._model.embed(list(texts))), dtype=np.float32)
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)
