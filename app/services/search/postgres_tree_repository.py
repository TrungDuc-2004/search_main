from __future__ import annotations

import asyncio
from typing import Any

import asyncpg

from app.core.settings import get_settings
from app.services.search.serializers import to_jsonable


class PostgresDocumentRepository:
    """Load authoritative document rows by Neo4j Document.pg_id."""

    def __init__(self):
        self.dsn = get_settings().postgres_dsn

    def load_by_pg_ids(self, pg_ids: list[str]) -> dict[str, dict[str, Any]]:
        ids = list(dict.fromkeys(str(value) for value in pg_ids if value))
        if not ids:
            return {}
        return asyncio.run(self._load_by_pg_ids(ids))

    async def _load_by_pg_ids(self, pg_ids: list[str]) -> dict[str, dict[str, Any]]:
        conn = await asyncpg.connect(self.dsn)
        try:
            documents = await conn.fetch(
                """
                SELECT
                    document_id,
                    title,
                    file_path,
                    keysearch,
                    metadata_id,
                    content_preview,
                    order_index,
                    page_start,
                    page_end,
                    created_at,
                    updated_at
                FROM document
                WHERE document_id = ANY($1::varchar[])
                """,
                pg_ids,
            )
            type_rows = await conn.fetch(
                """
                SELECT dt.document_id, t.typedoc_id, t.name, t.description
                FROM doc_type dt
                JOIN typedoc t ON t.typedoc_id = dt.typedoc_id
                WHERE dt.document_id = ANY($1::varchar[])
                """,
                pg_ids,
            )
        finally:
            await conn.close()

        out = {str(row["document_id"]): to_jsonable(dict(row)) for row in documents}
        for row in type_rows:
            document_id = str(row["document_id"])
            if document_id in out:
                out[document_id].setdefault("document_types", []).append(
                    to_jsonable(
                        {
                            "typedoc_id": row["typedoc_id"],
                            "name": row["name"],
                            "description": row["description"],
                        }
                    )
                )
        return out


class PostgresTreeRepository:
    """Optional fallback when Neo4j has not been synced yet.

    PostgreSQL has SUBJECT/CLASS/TOPIC/CONCEPT/DOCUMENT plus CLASS_SUBJECT and DOC_CONCEPT.
    It intentionally does not own Keyword/TopicBag, so this fallback only builds the tree.
    """

    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    async def fetch_tree_by_topic(
        self,
        topic_id: str,
        document_ids: list[str] | None = None,
        class_id: str | None = None,
        subject_id: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = """
        SELECT
            c.class_id,
            c.grade,
            c.section,
            s.subject_id,
            s.name AS subject_name,
            t.topic_id,
            t.name AS topic_name,
            cp.concept_id,
            cp.name AS concept_name,
            cp.definition AS concept_definition,
            d.document_id,
            d.title AS document_title,
            d.file_path,
            d.keysearch,
            d.content_preview,
            d.order_index,
            d.page_start,
            d.page_end
        FROM topic t
        JOIN subject s ON s.subject_id = t.subject_id
        LEFT JOIN class_subject cs ON cs.subject_id = s.subject_id
        LEFT JOIN class c ON c.class_id = cs.class_id
        LEFT JOIN doc_concept dc ON dc.topic_id = t.topic_id
        LEFT JOIN concept cp ON cp.concept_id = dc.concept_id
        LEFT JOIN document d ON d.document_id = dc.document_id
        WHERE t.topic_id = $1
          AND ($2::varchar IS NULL OR c.class_id = $2)
          AND ($3::varchar IS NULL OR s.subject_id = $3)
          AND ($4::varchar[] IS NULL OR d.document_id = ANY($4::varchar[]))
        ORDER BY d.order_index NULLS LAST, d.page_start NULLS LAST, cp.name NULLS LAST, d.title NULLS LAST
        LIMIT 200
        """
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(sql, str(topic_id), class_id, subject_id, document_ids or None)
        return [self._format(dict(row)) for row in rows]

    def _format(self, row: dict[str, Any]) -> dict[str, Any]:
        class_node = {
            "class_id": row.get("class_id"),
            "grade": row.get("grade"),
            "section": row.get("section"),
        } if row.get("class_id") else None
        subject = {
            "subject_id": row.get("subject_id"),
            "name": row.get("subject_name"),
        } if row.get("subject_id") else None
        topic = {
            "topic_id": row.get("topic_id"),
            "name": row.get("topic_name"),
        } if row.get("topic_id") else None
        concept = {
            "concept_id": row.get("concept_id"),
            "name": row.get("concept_name"),
            "definition": row.get("concept_definition"),
        } if row.get("concept_id") else None
        document = {
            "document_id": row.get("document_id"),
            "title": row.get("document_title"),
            "file_path": row.get("file_path"),
            "keysearch": row.get("keysearch"),
            "content_preview": row.get("content_preview"),
            "order_index": row.get("order_index"),
            "page_start": row.get("page_start"),
            "page_end": row.get("page_end"),
        } if row.get("document_id") else None
        labels = [
            (class_node or {}).get("class_id"),
            (subject or {}).get("name"),
            (topic or {}).get("name"),
            (concept or {}).get("name"),
            (document or {}).get("title"),
        ]
        return {
            "class_node": class_node,
            "subject": subject,
            "topic": topic,
            "concept": concept,
            "document": document,
            "keyword": None,
            "breadcrumb": " > ".join(str(x) for x in labels if x),
        }
