"""Text embedding providers.

Priority:
  1. Sentence Transformers (real neural sentence embeddings) when the configured model
     is cached locally or downloadable.
  2. Deterministic hashed feature embedder (unit-normalised word + character n-gram
     vectors) when no model is available offline. Both produce L2-normalised vectors so
     FAISS inner product equals cosine similarity.
"""
import hashlib
import math
import os
from pathlib import Path
import re
import threading
import numpy as np

from models.extensions import logger

WORD_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,}")


class HashedEmbedder:
    """Offline, deterministic embedding fallback with cosine-comparable vectors."""

    def __init__(self, dim: int = 384):
        self.dim = dim
        self.name = f"Local hashed feature embedder ({dim}d)"

    def _features(self, text: str) -> dict[int, float]:
        tokens = WORD_RE.findall((text or "").lower())
        features: dict[int, float] = {}
        for token in tokens:
            # Whole-word hash plus character trigrams capture morphological variants
            # such as "predict"/"prediction" without an external model.
            pieces = [("w", token)]
            if len(token) >= 5:
                pieces += [("g", token[i:i + 3]) for i in range(len(token) - 2)]
            for kind, piece in pieces:
                digest = hashlib.blake2b(f"{kind}:{piece}".encode(), digest_size=8).digest()
                value = int.from_bytes(digest, "big")
                idx = value % self.dim
                sign = 1.0 if (value >> 63) else -1.0
                features[idx] = features.get(idx, 0.0) + sign * (1.0 + 0.35 * math.log1p(len(piece)))
        return features

    def encode(self, texts: list[str], normalize: bool = True) -> np.ndarray:
        matrix = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for idx, weight in self._features(text).items():
                matrix[row, idx] = weight
            norm = np.linalg.norm(matrix[row])
            if norm > 0:
                matrix[row] /= norm
        return matrix


def _cached_model_exists(model_name: str) -> bool:
    cache_root = Path(os.getenv("HF_HOME") or (Path.home() / ".cache" / "huggingface")) / "hub"
    folder = cache_root / ("models--" + model_name.replace("/", "--"))
    return (folder / "snapshots").is_dir() and any((folder / "snapshots").iterdir())


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name, local_files_only=True)
        self.name = f"SentenceTransformers: {model_name}"

    def encode(self, texts: list[str], normalize: bool = True) -> np.ndarray:
        vectors = self.model.encode(texts, normalize_embeddings=normalize, show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)


class EmbeddingService:
    def __init__(self, backend: str = "auto", model_name: str = "",
                 dim: int = 384, local_only: bool = True):
        self.dim = dim
        self._lock = threading.Lock()
        self._provider = None
        self.backend_requested = backend
        self.model_name = model_name
        self.local_only = local_only
        self.load_error = ""
        self._init_provider()

    def _init_provider(self) -> None:
        if self.backend_requested == "hashed":
            self._provider = HashedEmbedder(self.dim)
            return
        if self.local_only and not _cached_model_exists(self.model_name):
            self.load_error = f"No locally cached SentenceTransformers model '{self.model_name}'."
            if self.backend_requested == "sentence_transformers":
                raise RuntimeError(self.load_error)
            logger.info("%s; using offline hashed embedder", self.load_error)
            self._provider = HashedEmbedder(self.dim)
            return
        try:
            self._provider = SentenceTransformerEmbedder(self.model_name)
            logger.info("Embedding backend active: %s", self._provider.name)
        except Exception as exc:  # noqa: BLE001
            self.load_error = str(exc)[:250]
            if self.backend_requested == "sentence_transformers":
                raise RuntimeError(
                    f"SentenceTransformers model '{self.model_name}' could not be loaded: {exc}"
                ) from exc
            logger.info("SentenceTransformers unavailable (%s); using offline hashed embedder", self.load_error)
            self._provider = HashedEmbedder(self.dim)

    @property
    def backend_name(self) -> str:
        return self._provider.name

    @property
    def is_neural(self) -> bool:
        return isinstance(self._provider, SentenceTransformerEmbedder)

    def status(self) -> dict:
        return {
            "backend": "sentence_transformers" if self.is_neural else "hashed_local",
            "model": self.model_name if self.is_neural else "deterministic-hashed-ngrams",
            "dimension": self.dim,
            "active": self.backend_name,
            "note": "" if self.is_neural else (
                "Offline feature embeddings in use; set EMBEDDING_BACKEND=sentence_transformers "
                "with a locally cached model for neural embeddings."
            ),
            "load_error": self.load_error,
        }

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        with self._lock:
            return self._provider.encode(texts, normalize=True)
