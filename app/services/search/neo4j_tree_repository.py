from __future__ import annotations

from typing import Any

from neo4j import Driver

from app.core.settings import get_settings
from app.services.search.serializers import compact_node, to_jsonable


class Neo4jTreeRepository:
    """Graph traversal repository.

    Search no longer runs vector top-k in Neo4j. MongoDB vector-searches
    topic_bags first, then this repository returns the learning tree by matching
    Topic.mongo_id / Document.mongo_id. If configured as `auto`, it also falls
    back to topic_id/document_id so older data still works.
    """

    def __init__(self, driver: Driver):
        self.driver = driver
        self.settings = get_settings()

    def fetch_tree_by_topic_identity(
        self,
        topic_mongo_id: str | None = None,
        topic_id: str | None = None,
        document_mongo_ids: list[str] | None = None,
        document_ids: list[str] | None = None,
        class_id: str | None = None,
        subject_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return Class -> Subject -> Topic -> Concept -> Document -> Keyword rows.

        Main join path:
            MongoDB topic_bag.topic_id -> MongoDB topics._id -> Neo4j Topic.mongo_id
            MongoDB document._id       -> Neo4j Document.mongo_id

        Fallback path:
            Topic.topic_id / Document.document_id if SEARCH_NEO4J_JOIN_MODE=auto or id.
        """
        join_mode = self.settings.search_neo4j_join_mode
        has_document_filter = bool(document_mongo_ids or document_ids)

        cypher = """
        MATCH (cls:Class)-[:HAS_SUBJECT]->(subject:Subject)-[:HAS_TOPIC]->(topic:Topic)
        WHERE
          (
            ($join_mode IN ['auto', 'mongo_id'] AND $topic_mongo_id IS NOT NULL AND topic.mongo_id = $topic_mongo_id)
            OR
            ($join_mode IN ['auto', 'id'] AND $topic_id IS NOT NULL AND topic.topic_id = $topic_id)
          )
          AND ($class_id IS NULL OR cls.class_id = $class_id OR cls.mongo_id = $class_id)
          AND ($subject_id IS NULL OR subject.subject_id = $subject_id OR subject.mongo_id = $subject_id)

        OPTIONAL MATCH (topic)-[:HAS_CONCEPT]-(concept:Concept)
        OPTIONAL MATCH (concept)-[]-(document:Document)
        WHERE
          $has_document_filter = false
          OR (
            document IS NOT NULL
            AND (
              ($join_mode IN ['auto', 'mongo_id'] AND document.mongo_id IN $document_mongo_ids)
              OR
              ($join_mode IN ['auto', 'id'] AND document.document_id IN $document_ids)
            )
          )
        OPTIONAL MATCH (document)-[]-(keyword:Keyword)
        RETURN DISTINCT
            properties(cls) AS class_node,
            properties(subject) AS subject,
            properties(topic) AS topic,
            properties(concept) AS concept,
            properties(document) AS document,
            properties(keyword) AS keyword
        ORDER BY
            coalesce(document.order_index, 999999),
            coalesce(document.page_start, 999999),
            coalesce(concept.name, ''),
            coalesce(document.title, '')
        LIMIT 300
        """
        params = {
            "join_mode": join_mode,
            "topic_mongo_id": str(topic_mongo_id) if topic_mongo_id else None,
            "topic_id": str(topic_id) if topic_id else None,
            "document_mongo_ids": [str(x) for x in document_mongo_ids] if document_mongo_ids else [],
            "document_ids": [str(x) for x in document_ids] if document_ids else [],
            "has_document_filter": has_document_filter,
            "class_id": str(class_id) if class_id else None,
            "subject_id": str(subject_id) if subject_id else None,
        }
        with self.driver.session(database=self.settings.neo4j_database) as session:
            return [self._format_row(record.data()) for record in session.run(cypher, **params)]

    def fetch_topic_branch(
        self,
        topic_mongo_id: str | None = None,
        topic_id: str | None = None,
        class_id: str | None = None,
        subject_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return documents and their keywords from exactly one matched topic branch."""
        cypher = """
        MATCH (cls:Class)-[:HAS_SUBJECT]->(subject:Subject)-[:HAS_TOPIC]->(topic:Topic)
        WHERE
          (
            ($join_mode IN ['auto', 'mongo_id'] AND $topic_mongo_id IS NOT NULL AND topic.mongo_id = $topic_mongo_id)
            OR
            ($join_mode IN ['auto', 'id'] AND $topic_id IS NOT NULL AND topic.topic_id = $topic_id)
          )
          AND ($class_id IS NULL OR cls.class_id = $class_id OR cls.mongo_id = $class_id)
          AND ($subject_id IS NULL OR subject.subject_id = $subject_id OR subject.mongo_id = $subject_id)
        MATCH (topic)-[:HAS_CONCEPT]->(concept:Concept)-[:HAS_DOCUMENT]->(document:Document)
        OPTIONAL MATCH (document)-[:HAS_KEYWORD]->(keyword:Keyword)
        RETURN
            properties(cls) AS class_node,
            properties(subject) AS subject,
            properties(topic) AS topic,
            properties(concept) AS concept,
            properties(document) AS document,
            collect(DISTINCT properties(keyword)) AS keywords
        ORDER BY
            coalesce(document.order_index, 999999),
            coalesce(document.page_start, 999999),
            coalesce(concept.name, ''),
            coalesce(document.title, '')
        LIMIT 300
        """
        params = {
            "join_mode": self.settings.search_neo4j_join_mode,
            "topic_mongo_id": str(topic_mongo_id) if topic_mongo_id else None,
            "topic_id": str(topic_id) if topic_id else None,
            "class_id": str(class_id) if class_id else None,
            "subject_id": str(subject_id) if subject_id else None,
        }
        with self.driver.session(database=self.settings.neo4j_database) as session:
            return [self._format_branch_row(record.data()) for record in session.run(cypher, **params)]

    # Backward-compatible method name for old callers.
    def fetch_tree_by_topic(
        self,
        topic_id: str,
        document_ids: list[str] | None = None,
        class_id: str | None = None,
        subject_id: str | None = None,
    ) -> list[dict[str, Any]]:
        return self.fetch_tree_by_topic_identity(
            topic_id=topic_id,
            topic_mongo_id=topic_id,
            document_ids=document_ids,
            document_mongo_ids=document_ids,
            class_id=class_id,
            subject_id=subject_id,
        )

    def _format_row(self, row: dict[str, Any]) -> dict[str, Any]:
        class_node = compact_node(row.get("class_node"))
        subject = compact_node(row.get("subject"))
        topic = compact_node(row.get("topic"))
        concept = compact_node(row.get("concept"))
        document = compact_node(row.get("document"))
        keyword = compact_node(row.get("keyword"))
        breadcrumb = self._breadcrumb(class_node, subject, topic, concept, document)
        return to_jsonable(
            {
                "class_node": class_node,
                "subject": subject,
                "topic": topic,
                "concept": concept,
                "document": document,
                "keyword": keyword,
                "breadcrumb": breadcrumb,
            }
        )

    def _format_branch_row(self, row: dict[str, Any]) -> dict[str, Any]:
        class_node = compact_node(row.get("class_node"))
        subject = compact_node(row.get("subject"))
        topic = compact_node(row.get("topic"))
        concept = compact_node(row.get("concept"))
        document = compact_node(row.get("document"))
        keywords = [compact_node(item) for item in row.get("keywords", []) if item]
        return to_jsonable(
            {
                "class_node": class_node,
                "subject": subject,
                "topic": topic,
                "concept": concept,
                "document": document,
                "keywords": keywords,
                "breadcrumb": self._breadcrumb(class_node, subject, topic, concept, document),
            }
        )

    @staticmethod
    def _label(node: dict | None) -> str | None:
        if not node:
            return None
        return (
            node.get("name")
            or node.get("title")
            or node.get("class_id")
            or node.get("subject_id")
            or node.get("topic_id")
            or node.get("concept_id")
            or node.get("document_id")
            or node.get("mongo_id")
        )

    def _breadcrumb(self, *nodes: dict | None) -> str:
        labels = [self._label(node) for node in nodes]
        return " > ".join([str(x) for x in labels if x])
