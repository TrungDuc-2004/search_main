from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from neo4j import Driver
from pymongo.database import Database

from app.core.settings import get_settings
from app.db.mongo import get_mongo_db
from app.db.neo4j import get_neo4j_driver
from app.schemas.search import SearchResponse
from app.services.search.search_service import SearchService

router = APIRouter(prefix="/search", tags=["search"])


@router.get("/topic-bag", response_model=SearchResponse)
def search_topic_bag(
    q: str = Query(..., min_length=1, description="User search query"),
    top_k: int = Query(default=None, ge=1, le=50),
    class_id: str | None = Query(default=None),
    subject_id: str | None = Query(default=None),
    include_topic_bags: bool = Query(default=False),
    mongo_db: Database = Depends(get_mongo_db),
    neo4j_driver: Driver = Depends(get_neo4j_driver),
):
    settings = get_settings()
    service = SearchService(mongo_db=mongo_db, neo4j_driver=neo4j_driver)
    return service.search(
        query=q,
        top_k=top_k or settings.search_top_k,
        class_id=class_id,
        subject_id=subject_id,
        include_topic_bags=include_topic_bags,
    )
