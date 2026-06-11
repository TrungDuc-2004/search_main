from __future__ import annotations

import math
from typing import Any

from app.services.search.normalizer import normalize_text


def cosine_similarity(a: list[float] | None, b: list[float] | None) -> float:
    """Return cosine similarity in the range [-1, 1].

    In this project the E5 embeddings are normalized, so the value is usually
    between 0 and 1 for relevant text. This is the real semantic score.
    """
    if not a or not b or len(a) != len(b):
        return 0.0

    dot = 0.0
    aa = 0.0
    bb = 0.0

    for x, y in zip(a, b):
        fx = float(x)
        fy = float(y)
        dot += fx * fy
        aa += fx * fx
        bb += fy * fy

    if aa <= 0 or bb <= 0:
        return 0.0

    return dot / (math.sqrt(aa) * math.sqrt(bb))


def compute_keyword_bonus(matched_keywords: list[dict[str, Any]] | None) -> float:
    """Compute optional ranking bonus from keyword evidence.

    This bonus is NOT the semantic similarity. It is only used for internal
    ranking when two results have similar vector scores.
    """
    if not matched_keywords:
        return 0.0

    bonus = 0.0
    for item in matched_keywords:
        matched_by = item.get("matched_by")
        if matched_by == "canonical":
            bonus += 8.0
        elif matched_by == "alias":
            bonus += 6.0
        elif matched_by == "semantic_topic_bag":
            bonus += 2.0

    return bonus


def compute_score_payload(
    vector_score: float,
    matched_keywords: list[dict[str, Any]] | None = None,
    document_hit: bool = False,
) -> dict[str, Any]:
    """Return all score fields used by the search response.

    Important convention:
    - score: semantic score only, same style as the original sample code.
      It stays around 0..1 and should be used as the public similarity score.
    - similarity_percent: score converted to percentage for UI display.
    - ranking_score: internal ranking score. It may be greater than 100 because
      it includes keyword/document bonuses.
    - score_breakdown: explanation for debugging.
    """
    semantic_score = float(vector_score or 0.0)
    semantic_percent = semantic_score * 100.0

    keyword_bonus = compute_keyword_bonus(matched_keywords)
    document_bonus = 15.0 if document_hit else 0.0
    ranking_score = semantic_percent + keyword_bonus + document_bonus

    return {
        "score": round(semantic_score, 4),
        "vector_score": round(semantic_score, 6),
        "similarity_percent": round(semantic_percent, 2),
        "ranking_score": round(ranking_score, 4),
        "score_breakdown": {
            "semantic_base": round(semantic_percent, 4),
            "keyword_bonus": round(keyword_bonus, 4),
            "document_bonus": round(document_bonus, 4),
            "total": round(ranking_score, 4),
        },
    }


def score_document_keywords(query: str, keywords: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Rank one document using only keywords attached to that document."""
    query_norm = normalize_text(query)
    query_tokens = set(query_norm.split())
    matched: list[dict[str, Any]] = []
    best_score = 0.0

    for keyword in keywords or []:
        canonical = (
            keyword.get("keyword_name")
            or keyword.get("name")
            or keyword.get("normalized_name")
        )
        candidates: list[tuple[str, str]] = []
        if canonical:
            candidates.append((str(canonical), "canonical"))

        aliases = keyword.get("aliases") or []
        if not isinstance(aliases, list):
            aliases = [aliases]
        for alias in aliases:
            if isinstance(alias, dict):
                text = alias.get("name") or alias.get("alias") or alias.get("text") or alias.get("value")
            else:
                text = alias
            if text:
                candidates.append((str(text), "alias"))

        keyword_best = 0.0
        keyword_match: dict[str, Any] | None = None
        for text, matched_by in candidates:
            term_norm = normalize_text(text)
            if not term_norm:
                continue

            term_tokens = set(term_norm.split())
            overlap = len(query_tokens & term_tokens) / len(term_tokens) if term_tokens else 0.0
            phrase_match = term_norm in query_norm
            score = 1.0 if phrase_match else overlap
            if matched_by == "alias":
                score *= 0.9

            if score > keyword_best:
                keyword_best = score
                keyword_match = {
                    "keyword_id": keyword.get("keyword_id"),
                    "keyword_name": canonical or text,
                    "matched_by": matched_by if phrase_match else "token_overlap",
                    "matched_text": text,
                    "score": round(score, 4),
                }

        if keyword_match and keyword_best > 0:
            matched.append(keyword_match)
            best_score = max(best_score, keyword_best)

    matched.sort(key=lambda item: item.get("score", 0.0), reverse=True)
    coverage_bonus = min(len(matched), 5) * 0.02
    return {
        "document_keyword_score": round(min(best_score + coverage_bonus, 1.0), 4),
        "document_matched_keywords": matched,
    }


# Backward-compatible helper.
# Use compute_score_payload(...) in new code.
def compute_final_score(vector_score: float, matched_keywords: list[dict], document_hit: bool) -> float:
    return compute_score_payload(vector_score, matched_keywords, document_hit)["score"]
