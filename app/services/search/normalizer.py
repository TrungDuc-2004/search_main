from __future__ import annotations

import re
import unicodedata

_SEARCH_NOISE_PATTERNS = (
    r"\btìm\b",
    r"\btìm kiếm\b",
    r"\bcho tôi\b",
    r"\bgiúp tôi\b",
    r"\bgiải thích\b",
    r"\bhướng dẫn\b",
    r"\blà gì\b",
    r"\bnội dung\b",
    r"\bvề\b",
)


def normalize_text(text: str | None) -> str:
    text = str(text or "").lower().strip()
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("đ", "d")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_search_query(query: str) -> str:
    text = str(query or "").strip()
    lowered = text.lower()
    for pattern in _SEARCH_NOISE_PATTERNS:
        lowered = re.sub(pattern, " ", lowered, flags=re.IGNORECASE)
    lowered = re.sub(r"\s+", " ", lowered).strip()
    return lowered or text


def unique_keep_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = normalize_text(item)
        if key and key not in seen:
            seen.add(key)
            out.append(str(item).strip())
    return out
