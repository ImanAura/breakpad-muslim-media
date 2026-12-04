"""Sentence embeddings with all-MiniLM-L6-v2 through fastembed (ONNX on CPU, no torch, no API)."""
from __future__ import annotations

import logging
import threading

import numpy as np

from . import config

log = logging.getLogger("breakpad.embed")
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DIM = 384
_model = None
_lock = threading.Lock()


def _get():
    global _model
    if _model is None:
        from fastembed import TextEmbedding

        log.info("loading embedding model %s", MODEL_NAME)
        _model = TextEmbedding(MODEL_NAME, cache_dir=str(config.DATA_DIR / "models"), threads=2)
    return _model


def embed(texts: list[str]) -> np.ndarray:
    """Returns L2-normalized float32 vectors, shape (n, 384). Thread-safe; call via asyncio.to_thread."""
    if not texts:
        return np.zeros((0, DIM), dtype=np.float32)
    with _lock:
        vecs = np.array(list(_get().embed(texts, batch_size=64)), dtype=np.float32)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return vecs / norms


def to_blob(v: np.ndarray) -> bytes:
    return v.astype(np.float32).tobytes()


def from_blob(b: bytes | None) -> np.ndarray | None:
    if not b:
        return None
    return np.frombuffer(b, dtype=np.float32)
