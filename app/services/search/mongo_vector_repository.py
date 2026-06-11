from __future__ import annotations

from typing import Any

from pymongo.database import Database

from app.core.settings import get_settings
from app.services.search.scoring import cosine_similarity
from app.services.search.serializers import to_jsonable


class MongoTopicBagVectorRepository:
    """Vector search over MongoDB topic_bags.embedding.

    `topic_bags` is the semantic search unit. Neo4j is not used for top-k search;
    Neo4j is queried only after MongoDB has returned topic candidates.
    """

    def __init__(self, db: Database):
        self.db = db
        self.settings = get_settings()
        self.collection = db[self.settings.mongo_topic_bag_collection]

    def search(
        self,
        query_embedding: list[float],
        top_k: int | None = None,
        class_id: str | None = None,
        subject_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if self.settings.search_vector_backend == "atlas":
            return self._search_atlas(query_embedding, top_k, class_id, subject_id)
        return self._search_local(query_embedding, top_k, class_id, subject_id)

    def _base_filter(self, class_id: str | None, subject_id: str | None) -> dict[str, Any]:
        filters: dict[str, Any] = {"is_deleted": {"$ne": True}}
        # Keep these filters simple so they work both in normal find() and Atlas $vectorSearch filter.
        # If your topic_bags store class/subject Mongo ObjectIds instead, add class_mongo_id/subject_mongo_id
        # fields during sync and change these two lines accordingly.
        if class_id:
            filters["class_id"] = str(class_id)
        if subject_id:
            filters["subject_id"] = str(subject_id)
        return filters

    @staticmethod
    def _projection(vector_path: str | None = None) -> dict[str, Any]:
        projection = {
            "_id": 1,
            "mongo_id": 1,
            "map_id": 1,
            "topic_bag_id": 1,
            "topic_id": 1,
            "topic_mongo_id": 1,
            "topic_name": 1,
            "subject_id": 1,
            "subject_mongo_id": 1,
            "class_id": 1,
            "class_mongo_id": 1,
            "keyword_refs": 1,
            "embedding_text": 1,
        }
        if vector_path:
            projection[vector_path] = 1
        return projection

    def _search_atlas(
        self,
        query_embedding: list[float],
        top_k: int | None,
        class_id: str | None,
        subject_id: str | None,
    ) -> list[dict[str, Any]]:
        limit = top_k or self.settings.search_top_k
        pipeline = [
            {
                "$vectorSearch": {
                    "index": self.settings.mongo_vector_index,
                    "path": self.settings.mongo_vector_path,
                    "queryVector": query_embedding,
                    "numCandidates": max(self.settings.search_num_candidates, limit * 10),
                    "limit": limit,
                    "filter": self._base_filter(class_id, subject_id),
                }
            },
            {
                "$project": {
                    **self._projection(),
                    "score": {"$meta": "vectorSearchScore"},
                }
            },
        ]
        return [to_jsonable(x) for x in self.collection.aggregate(pipeline)]

    def _search_local(
        self,
        query_embedding: list[float],
        top_k: int | None,
        class_id: str | None,
        subject_id: str | None,
    ) -> list[dict[str, Any]]:
        limit = top_k or self.settings.search_top_k
        mongo_filter = self._base_filter(class_id, subject_id)
        mongo_filter[self.settings.mongo_vector_path] = {"$exists": True, "$type": "array"}
        projection = self._projection(self.settings.mongo_vector_path)
        cursor = self.collection.find(mongo_filter, projection).limit(self.settings.search_local_scan_limit)
        scored: list[dict[str, Any]] = []
        for item in cursor:
            vec = item.get(self.settings.mongo_vector_path)
            score = cosine_similarity(query_embedding, vec)
            if score < self.settings.search_min_vector_score:
                continue
            item.pop(self.settings.mongo_vector_path, None)
            item["score"] = score
            scored.append(to_jsonable(item))
        scored.sort(key=lambda x: x.get("score", 0.0), reverse=True)
        return scored[:limit]
