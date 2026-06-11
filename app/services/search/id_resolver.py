from __future__ import annotations

from typing import Any

from bson import ObjectId


def object_id_or_none(value: Any) -> ObjectId | None:
    """Return ObjectId when value can be interpreted as a MongoDB _id."""
    if isinstance(value, ObjectId):
        return value
    if value is None:
        return None
    text = str(value).strip()
    if ObjectId.is_valid(text):
        return ObjectId(text)
    return None


def as_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def first_non_empty(*values: Any) -> str | None:
    for value in values:
        text = as_str(value)
        if text:
            return text
    return None


def mongo_id_from_doc(doc: dict | None, configured_fields: list[str] | None = None) -> str | None:
    """Extract the value that should be stored as node.mongo_id in Neo4j.

    By convention this is Mongo `_id`, but some older sync flows use map_id or
    explicit mongo_id. The configured field list keeps the repository compatible
    with either style.
    """
    if not doc:
        return None
    fields = configured_fields or ["_id", "map_id", "mongo_id"]
    for field in fields:
        if field in doc and doc.get(field) is not None:
            return str(doc[field])
    if doc.get("_id") is not None:
        return str(doc["_id"])
    return None
