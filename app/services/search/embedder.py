from __future__ import annotations

from functools import lru_cache
from typing import Iterable

import numpy as np
from sentence_transformers import SentenceTransformer

from app.core.settings import get_settings


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    settings = get_settings()
    return SentenceTransformer(settings.search_embedding_model, device=settings.search_device)


def _encode(texts: Iterable[str]) -> list[list[float]]:
    model = get_embedding_model()
    vectors = model.encode(
        list(texts),
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    vectors = np.asarray(vectors, dtype=np.float32)
    return vectors.tolist()


def embed_query(text: str) -> list[float]:
    return _encode([f"query: {text}"])[0]


def embed_passage(text: str) -> list[float]:
    return _encode([f"passage: {text}"])[0]
