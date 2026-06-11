from __future__ import annotations

from datetime import date, datetime
from typing import Any

from bson import ObjectId


def to_jsonable(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, list):
        return [to_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    return value


def compact_node(node: dict | None, preferred_keys: tuple[str, ...] = ()) -> dict | None:
    if not node:
        return None
    base_keys = (
        "pg_id",
        "mongo_id",
        "class_id",
        "subject_id",
        "topic_id",
        "concept_id",
        "document_id",
        "keyword_id",
        "metadata_id",
        "name",
        "title",
        "description",
        "definition",
        "normalized_name",
        "file_path",
        "content_preview",
        "page_start",
        "page_end",
        "order_index",
    )
    keys = preferred_keys + base_keys
    out = {k: node.get(k) for k in keys if k in node and node.get(k) is not None}
    return to_jsonable(out)
