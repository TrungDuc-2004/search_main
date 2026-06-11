from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    q: str = Field(..., min_length=1)
    top_k: int = Field(default=10, ge=1, le=50)
    class_id: str | None = None
    subject_id: str | None = None
    include_topic_bags: bool = False


class MatchedKeyword(BaseModel):
    keyword_id: str | None = None
    keyword_mongo_id: str | None = None
    keyword_name: str | None = None
    matched_by: str
    matched_text: str | None = None
    score_bonus: float = 0.0


class ScoreBreakdown(BaseModel):
    semantic_base: float = 0.0
    keyword_bonus: float = 0.0
    document_bonus: float = 0.0
    total: float = 0.0


class SearchResult(BaseModel):
    # score follows the original sample code: pure vector similarity, usually 0..1.
    score: float
    vector_score: float

    # UI/debug fields.
    similarity_percent: float = 0.0
    ranking_score: float = 0.0
    score_breakdown: ScoreBreakdown = Field(default_factory=ScoreBreakdown)
    document_keyword_score: float = 0.0
    document_matched_keywords: list[dict[str, Any]] = Field(default_factory=list)

    topic_bag_id: str | None = None
    topic_id: str | None = None
    topic_mongo_id: str | None = None
    matched_keywords: list[MatchedKeyword] = Field(default_factory=list)
    class_node: dict[str, Any] | None = None
    subject: dict[str, Any] | None = None
    topic: dict[str, Any] | None = None
    concept: dict[str, Any] | None = None
    document: dict[str, Any] | None = None
    keyword: dict[str, Any] | None = None
    keywords: list[dict[str, Any]] = Field(default_factory=list)
    breadcrumb: str | None = None


class SearchResponse(BaseModel):
    query: str
    clean_query: str
    vector_backend: str
    neo4j_join_mode: str | None = None
    total: int
    top_topic_bags: list[dict[str, Any]] = Field(default_factory=list)
    results: list[SearchResult] = Field(default_factory=list)
