from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pymongo.database import Database

from app.core.settings import get_settings
from app.services.search.embedder import embed_passage
from app.services.search.normalizer import normalize_text, unique_keep_order


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _keyword_terms(keyword_doc: dict | None) -> list[str]:
    if not keyword_doc:
        return []
    terms: list[str] = []
    for field in ("name", "keyword_name", "title", "normalized_name"):
        if keyword_doc.get(field):
            terms.append(str(keyword_doc[field]))
    for alias_field in ("aliases", "alias", "keyword_aliases", "variants", "synonyms"):
        for item in _as_list(keyword_doc.get(alias_field)):
            if isinstance(item, dict):
                text = item.get("name") or item.get("alias") or item.get("text") or item.get("value")
            else:
                text = item
            if text:
                terms.append(str(text))
    return terms


def build_topic_bag_embedding_text(db: Database, topic_bag: dict) -> str:
    terms: list[str] = []

    topic_id = topic_bag.get("topic_id")
    topic = None
    if topic_id:
        topic = db.topics.find_one({"topic_id": str(topic_id)}) or db.topics.find_one({"map_id": str(topic_id)})

    for source in (topic_bag, topic or {}):
        for field in ("topic_name", "name", "title", "description"):
            if source.get(field):
                terms.append(str(source[field]))

    keyword_ids: list[str] = []
    for ref in topic_bag.get("keyword_refs", []) or []:
        if not isinstance(ref, dict):
            continue
        for field in ("keyword_name", "name", "title", "normalized_name"):
            if ref.get(field):
                terms.append(str(ref[field]))
        for alias in _as_list(ref.get("aliases")):
            if alias:
                terms.append(str(alias))
        if ref.get("keyword_id"):
            keyword_ids.append(str(ref["keyword_id"]))

    if keyword_ids:
        for kw in db.keywords.find({"keyword_id": {"$in": keyword_ids}}):
            terms.extend(_keyword_terms(kw))

    # Remove very short duplicates after normalization.
    terms = [t for t in unique_keep_order(terms) if normalize_text(t)]
    return " | ".join(terms)


def rebuild_one_topic_bag_embedding(db: Database, topic_bag_id: str | None = None, topic_id: str | None = None) -> dict:
    query: dict[str, Any]
    if topic_bag_id:
        query = {"topic_bag_id": topic_bag_id}
    elif topic_id:
        query = {"topic_id": topic_id}
    else:
        raise ValueError("topic_bag_id or topic_id is required")

    topic_bag = db.topic_bags.find_one(query)
    if not topic_bag:
        raise LookupError(f"topic_bag not found: {query}")

    embedding_text = build_topic_bag_embedding_text(db, topic_bag)
    if not embedding_text:
        raise ValueError(f"empty embedding_text for topic_bag: {query}")

    embedding = embed_passage(embedding_text)
    settings = get_settings()
    now = datetime.now(timezone.utc)

    db.topic_bags.update_one(
        {"_id": topic_bag["_id"]},
        {
            "$set": {
                "embedding_text": embedding_text,
                "embedding": embedding,
                "embedding_model": settings.search_embedding_model,
                "embedding_dim": len(embedding),
                "search_updated_at": now,
            }
        },
    )

    return {
        "topic_bag_id": topic_bag.get("topic_bag_id"),
        "topic_id": topic_bag.get("topic_id"),
        "embedding_dim": len(embedding),
        "embedding_text": embedding_text,
    }


def rebuild_all_topic_bag_embeddings(db: Database, limit: int | None = None) -> list[dict]:
    cursor = db.topic_bags.find({})
    if limit:
        cursor = cursor.limit(limit)
    results = []
    for bag in cursor:
        results.append(rebuild_one_topic_bag_embedding(db, topic_bag_id=bag.get("topic_bag_id"), topic_id=bag.get("topic_id")))
    return results
