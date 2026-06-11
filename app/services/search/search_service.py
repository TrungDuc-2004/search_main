from __future__ import annotations

from typing import Any

from neo4j import Driver
from pymongo.database import Database

from app.core.settings import get_settings
from app.services.search.embedder import embed_query
from app.services.search.mongo_detail_repository import MongoDetailRepository
from app.services.search.mongo_vector_repository import MongoTopicBagVectorRepository
from app.services.search.neo4j_tree_repository import Neo4jTreeRepository
from app.services.search.normalizer import clean_search_query
from app.services.search.postgres_tree_repository import PostgresDocumentRepository
from app.services.search.scoring import compute_score_payload, score_document_keywords
from app.services.search.serializers import to_jsonable


class SearchService:
    """Embedding-first MongoDB search + Neo4j tree traversal.

    Runtime flow:
        query -> E5 embedding -> MongoDB topic_bags.embedding top-k
        -> resolve topic_bag topic_id to Neo4j Topic.mongo_id
        -> Neo4j exact topic branch: Topic -> Concept -> Document -> Keyword
        -> rank documents by their own keywords
        -> PostgreSQL document lookup by Neo4j Document.pg_id
        -> MongoDB detail lookup by PostgreSQL document.metadata_id

    Score convention:
        score              = semantic vector score only, same style as sample code, around 0..1
        similarity_percent = score * 100, for UI display
        ranking_score      = internal sorting score, may exceed 100 because it includes bonuses
    """

    def __init__(self, mongo_db: Database, neo4j_driver: Driver):
        self.settings = get_settings()
        self.mongo_vectors = MongoTopicBagVectorRepository(mongo_db)
        self.mongo_details = MongoDetailRepository(mongo_db)
        self.neo4j_tree = Neo4jTreeRepository(neo4j_driver)
        self.postgres_documents = PostgresDocumentRepository()

    def search(
        self,
        query: str,
        top_k: int | None = None,
        class_id: str | None = None,
        subject_id: str | None = None,
        include_topic_bags: bool = False,
    ) -> dict[str, Any]:
        clean_query = clean_search_query(query)
        query_embedding = embed_query(clean_query)

        top_bags = self.mongo_vectors.search(
            query_embedding=query_embedding,
            top_k=top_k,
            class_id=class_id,
            subject_id=subject_id,
        )

        results: list[dict[str, Any]] = []
        seen_result_keys: set[tuple[str | None, str | None]] = set()

        for bag in top_bags:
            topic_identity = self.mongo_details.resolve_topic_identity(bag)
            topic_id = topic_identity.get("topic_id")
            topic_mongo_id = topic_identity.get("topic_mongo_id")
            if not topic_id and not topic_mongo_id:
                continue

            tree_rows = self.neo4j_tree.fetch_topic_branch(
                topic_mongo_id=topic_mongo_id,
                topic_id=topic_id,
                class_id=class_id,
                subject_id=subject_id,
            )

            vector_score = float(bag.get("score") or 0.0)
            pg_ids = [
                str((row.get("document") or {}).get("pg_id"))
                for row in tree_rows
                if (row.get("document") or {}).get("pg_id")
            ]
            postgres_documents = self.postgres_documents.load_by_pg_ids(pg_ids)

            for row in tree_rows:
                neo4j_document = row.get("document") or {}
                pg_id = str(neo4j_document.get("pg_id") or "") or None
                document_id = str(neo4j_document.get("document_id") or "") or None
                key = (topic_mongo_id or topic_id, pg_id or document_id)
                if key in seen_result_keys:
                    continue

                keyword_payload = score_document_keywords(clean_query, row.get("keywords"))
                if keyword_payload["document_keyword_score"] <= 0:
                    continue

                seen_result_keys.add(key)
                postgres_document = postgres_documents.get(pg_id or "", {})
                metadata_id = postgres_document.get("metadata_id")
                mongo_document = self.mongo_details.enrich_document_by_metadata_id(
                    metadata_id=metadata_id,
                    document_id=postgres_document.get("document_id") or document_id,
                ) or {}
                document = {**neo4j_document, **postgres_document, **mongo_document}

                score_payload = compute_score_payload(
                    vector_score=vector_score,
                    matched_keywords=None,
                    document_hit=False,
                )
                document_keyword_score = keyword_payload["document_keyword_score"]
                score_payload["ranking_score"] = round(document_keyword_score * 100.0 + vector_score, 4)
                score_payload["score_breakdown"]["semantic_base"] = round(vector_score, 4)
                score_payload["score_breakdown"]["keyword_bonus"] = round(document_keyword_score * 100.0, 4)
                score_payload["score_breakdown"]["total"] = score_payload["ranking_score"]

                results.append(
                    {
                        **score_payload,
                        **keyword_payload,
                        "topic_bag_id": bag.get("topic_bag_id") or bag.get("_id"),
                        "topic_id": topic_id,
                        "topic_mongo_id": topic_mongo_id,
                        "matched_keywords": [],
                        "class_node": row.get("class_node"),
                        "subject": row.get("subject"),
                        "topic": row.get("topic"),
                        "concept": row.get("concept"),
                        "document": document or None,
                        "keyword": None,
                        "keywords": row.get("keywords") or [],
                        "breadcrumb": row.get("breadcrumb"),
                    }
                )

        # Sort by internal ranking score, but expose score as pure semantic score.
        results.sort(key=lambda x: x.get("ranking_score", 0.0), reverse=True)
        results = results[: (top_k or self.settings.search_top_k)]

        response = {
            "query": query,
            "clean_query": clean_query,
            "vector_backend": self.settings.search_vector_backend,
            "neo4j_join_mode": self.settings.search_neo4j_join_mode,
            "total": len(results),
            "top_topic_bags": top_bags if include_topic_bags else [],
            "results": results,
        }
        return to_jsonable(response)
