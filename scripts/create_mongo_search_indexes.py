from __future__ import annotations

from pathlib import Path
import sys

from pymongo import ASCENDING

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db.mongo import get_mongo_db  # noqa: E402


def main() -> None:
    db = get_mongo_db()

    # Regular indexes used by both local and Atlas vector modes.
    db.topic_bags.create_index([("topic_id", ASCENDING)], unique=True, sparse=True)
    db.topic_bags.create_index([("topic_mongo_id", ASCENDING)], sparse=True)
    db.topic_bags.create_index([("map_id", ASCENDING)], sparse=True)
    db.topic_bags.create_index([("subject_id", ASCENDING), ("is_deleted", ASCENDING)], sparse=True)
    db.topic_bags.create_index([("class_id", ASCENDING), ("is_deleted", ASCENDING)], sparse=True)
    db.topic_bags.create_index([("keyword_refs.keyword_id", ASCENDING), ("is_deleted", ASCENDING)], sparse=True)
    db.topic_bags.create_index([("embedding_model", ASCENDING), ("embedding_dim", ASCENDING)], sparse=True)
    db.document_keywords.create_index([("keyword_id", ASCENDING), ("document_id", ASCENDING)], sparse=True)
    db.document_keywords.create_index([("keyword_mongo_id", ASCENDING), ("document_mongo_id", ASCENDING)], sparse=True)
    db.documents.create_index([("document_id", ASCENDING)], unique=True, sparse=True)
    db.documents.create_index([("map_id", ASCENDING)], unique=True, sparse=True)
    db.documents.create_index([("mongo_id", ASCENDING)], sparse=True)
    db.keywords.create_index([("keyword_id", ASCENDING)], unique=True, sparse=True)
    db.keywords.create_index([("map_id", ASCENDING)], unique=True, sparse=True)
    db.keywords.create_index([("mongo_id", ASCENDING)], sparse=True)
    db.keywords.create_index([("normalized_name", ASCENDING)], sparse=True)

    print("Regular MongoDB search indexes are ready.")
    print("For Atlas Vector Search, create the vector index from MONGODB_VECTOR_INDEX.json manually in Atlas UI/API.")


if __name__ == "__main__":
    main()
