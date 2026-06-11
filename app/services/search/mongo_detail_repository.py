from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo.database import Database

from app.core.settings import get_settings
from app.services.search.id_resolver import as_str, first_non_empty, mongo_id_from_doc, object_id_or_none
from app.services.search.normalizer import normalize_text
from app.services.search.serializers import to_jsonable


class MongoDetailRepository:
    """MongoDB helper for the search pipeline.

    MongoDB remains the source of truth. Search first gets top-k topic_bags from
    MongoDB vector search, then this repository resolves:
    - topic_bag topic_id -> Neo4j Topic.mongo_id
    - matched keyword refs / aliases
    - keyword -> document_ids
    - document_id -> Neo4j Document.mongo_id
    """

    def __init__(self, db: Database):
        self.db = db
        settings = get_settings()
        self.mongo_id_fields = [x.strip() for x in settings.search_mongo_id_fields.split(",") if x.strip()]

    # ---------------------------------------------------------------------
    # Keyword helpers
    # ---------------------------------------------------------------------
    def load_keyword_map(self, keyword_ids: list[str]) -> dict[str, dict]:
        ids = [str(x) for x in keyword_ids if x]
        if not ids:
            return {}
        object_ids = [object_id_or_none(x) for x in ids]
        object_ids = [x for x in object_ids if x]
        query: dict[str, Any] = {
            "$or": [
                {"keyword_id": {"$in": ids}},
                {"map_id": {"$in": ids}},
                {"mongo_id": {"$in": ids}},
            ]
        }
        if object_ids:
            query["$or"].append({"_id": {"$in": object_ids}})
        docs = self.db.keywords.find(query)
        out: dict[str, dict] = {}
        for doc in docs:
            item = to_jsonable(doc)
            for key in (doc.get("keyword_id"), doc.get("map_id"), doc.get("mongo_id"), doc.get("_id")):
                if key is not None:
                    out[str(key)] = item
        return out

    def match_keywords_inside_topic_bag(self, query: str, topic_bag: dict) -> list[dict[str, Any]]:
        """Match query text against keyword refs inside a topic_bag.

        Embedding already selected the topic_bag. This step only explains/refines
        which keywords in that bag look relevant. If no text keyword matches, the
        semantic topic_bag hit is still kept.
        """
        query_norm = normalize_text(query)
        refs = topic_bag.get("keyword_refs", []) or []
        ref_keyword_ids = [str(ref.get("keyword_id")) for ref in refs if isinstance(ref, dict) and ref.get("keyword_id")]
        keyword_map = self.load_keyword_map(ref_keyword_ids)

        matched: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        for ref in refs:
            if not isinstance(ref, dict):
                continue
            keyword_ref_id = as_str(ref.get("keyword_id"))
            keyword_doc = keyword_map.get(keyword_ref_id or "", {})
            keyword_id = first_non_empty(
                keyword_doc.get("keyword_id"),
                ref.get("keyword_id"),
                keyword_doc.get("map_id"),
                keyword_doc.get("_id"),
            )
            keyword_mongo_id = mongo_id_from_doc(keyword_doc, self.mongo_id_fields) or as_str(ref.get("keyword_mongo_id"))
            keyword_name = (
                ref.get("keyword_name")
                or ref.get("name")
                or keyword_doc.get("keyword_name")
                or keyword_doc.get("name")
                or keyword_doc.get("normalized_name")
            )
            candidate_terms: list[tuple[str, str]] = []
            if keyword_name:
                candidate_terms.append((str(keyword_name), "canonical"))

            for source in (ref, keyword_doc):
                for alias_field in ("aliases", "alias", "keyword_aliases", "variants", "synonyms"):
                    value = source.get(alias_field) if isinstance(source, dict) else None
                    values = value if isinstance(value, list) else ([value] if value else [])
                    for item in values:
                        if isinstance(item, dict):
                            text = item.get("name") or item.get("alias") or item.get("text") or item.get("value")
                        else:
                            text = item
                        if text:
                            candidate_terms.append((str(text), "alias"))

            for text, matched_by in candidate_terms:
                term_norm = normalize_text(text)
                if term_norm and term_norm in query_norm:
                    key = keyword_id or keyword_mongo_id or term_norm
                    if key in seen_ids:
                        break
                    seen_ids.add(key)
                    matched.append(
                        {
                            "keyword_id": keyword_id,
                            "keyword_mongo_id": keyword_mongo_id,
                            "keyword_name": str(keyword_name) if keyword_name else text,
                            "matched_by": matched_by,
                            "matched_text": text,
                            "score_bonus": 8.0 if matched_by == "canonical" else 6.0,
                        }
                    )
                    break

        if not matched:
            matched.append(
                {
                    "keyword_id": None,
                    "keyword_mongo_id": None,
                    "keyword_name": None,
                    "matched_by": "semantic_topic_bag",
                    "matched_text": None,
                    "score_bonus": 2.0,
                }
            )
        return matched

    # ---------------------------------------------------------------------
    # Topic/document ID resolution for Neo4j mongo_id joins
    # ---------------------------------------------------------------------
    def resolve_topic_identity(self, topic_bag: dict) -> dict[str, str | None]:
        """Resolve a topic_bag into both logical topic_id and Neo4j mongo_id."""
        topic_ref = first_non_empty(
            topic_bag.get("topic_id"),
            topic_bag.get("topic_map_id"),
            topic_bag.get("topic_mongo_id"),
        )
        topic_doc = None
        topic_oid = object_id_or_none(topic_ref)
        if topic_oid:
            topic_doc = self.db.topics.find_one({"_id": topic_oid})
        if not topic_doc and topic_ref:
            topic_doc = self.db.topics.find_one(
                {
                    "$or": [
                        {"topic_id": topic_ref},
                        {"map_id": topic_ref},
                        {"mongo_id": topic_ref},
                    ]
                }
            )
        topic_id = first_non_empty(
            (topic_doc or {}).get("topic_id"),
            topic_bag.get("topic_code"),
            topic_bag.get("topic_id"),
        )
        topic_mongo_id = (
            as_str(topic_bag.get("topic_mongo_id"))
            or mongo_id_from_doc(topic_doc, self.mongo_id_fields)
            or (as_str(topic_ref) if object_id_or_none(topic_ref) else None)
        )
        return {"topic_id": topic_id, "topic_mongo_id": topic_mongo_id}

    def find_document_identities_by_keywords(self, keyword_ids: list[str], keyword_mongo_ids: list[str] | None = None) -> list[dict[str, str | None]]:
        ids = [str(x) for x in keyword_ids if x]
        mongo_ids = [str(x) for x in (keyword_mongo_ids or []) if x]
        if not ids and not mongo_ids:
            return []

        ors: list[dict[str, Any]] = []
        if ids:
            ors.append({"keyword_id": {"$in": ids}})
        if mongo_ids:
            ors.append({"keyword_mongo_id": {"$in": mongo_ids}})
        query: dict[str, Any] = {"is_deleted": {"$ne": True}, "$or": ors}
        cursor = self.db.document_keywords.find(query, {"document_id": 1, "document_mongo_id": 1, "_id": 0})

        identities: list[dict[str, str | None]] = []
        seen: set[tuple[str | None, str | None]] = set()
        for row in cursor:
            document_ref = first_non_empty(row.get("document_id"), row.get("document_mongo_id"))
            if not document_ref:
                continue
            identity = self.resolve_document_identity(document_ref)
            key = (identity.get("document_id"), identity.get("document_mongo_id"))
            if key in seen:
                continue
            seen.add(key)
            identities.append(identity)
        return identities

    def resolve_document_identity(self, document_ref: str) -> dict[str, str | None]:
        doc = None
        oid = object_id_or_none(document_ref)
        if oid:
            doc = self.db.documents.find_one({"_id": oid})
        if not doc:
            doc = self.db.documents.find_one(
                {
                    "$or": [
                        {"document_id": str(document_ref)},
                        {"map_id": str(document_ref)},
                        {"mongo_id": str(document_ref)},
                    ]
                }
            )
        document_id = first_non_empty((doc or {}).get("document_id"), document_ref)
        document_mongo_id = mongo_id_from_doc(doc, self.mongo_id_fields) or (str(document_ref) if oid else None)
        return {"document_id": document_id, "document_mongo_id": document_mongo_id}

    def enrich_document_from_mongo(self, document_id: str | None = None, document_mongo_id: str | None = None) -> dict | None:
        doc = None
        if document_mongo_id:
            oid = object_id_or_none(document_mongo_id)
            if oid:
                doc = self.db.documents.find_one({"_id": oid})
            if not doc:
                doc = self.db.documents.find_one({"mongo_id": str(document_mongo_id)})
        if not doc and document_id:
            doc = self.db.documents.find_one(
                {
                    "$or": [
                        {"document_id": str(document_id)},
                        {"map_id": str(document_id)},
                        {"mongo_id": str(document_id)},
                    ]
                }
            )
        if not doc:
            return None

        doc_id = first_non_empty(doc.get("document_id"), document_id)
        if doc_id:
            metadata = self.db.document_metadata.find_one({"document_id": str(doc_id)})
            if metadata:
                doc["metadata"] = metadata
            doc_type_rows = list(self.db.doc_types.find({"document_id": str(doc_id)}, {"_id": 0}))
            if doc_type_rows:
                doc["doc_types"] = doc_type_rows
        return to_jsonable(doc)

    def enrich_document_by_metadata_id(self, metadata_id: str | None, document_id: str | None = None) -> dict | None:
        """Use PostgreSQL document.metadata_id to load the remaining MongoDB detail."""
        doc = None
        oid = object_id_or_none(metadata_id)
        if oid:
            doc = self.db.documents.find_one({"_id": oid})
        if not doc and metadata_id:
            doc = self.db.documents.find_one({"metadata_id": str(metadata_id)})
        if not doc and document_id:
            return self.enrich_document_from_mongo(document_id=document_id)
        if not doc:
            return None

        doc_id = first_non_empty(doc.get("document_id"), document_id)
        if doc_id:
            metadata = self.db.document_metadata.find_one({"document_id": str(doc_id)})
            if metadata:
                doc["metadata_detail"] = metadata
            doc_type_rows = list(self.db.doc_types.find({"document_id": str(doc_id)}, {"_id": 0}))
            if doc_type_rows:
                doc["doc_types"] = doc_type_rows
        return to_jsonable(doc)
