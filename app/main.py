from __future__ import annotations

from fastapi import FastAPI

from app.core.settings import get_settings
from app.db.mongo import close_mongo_client
from app.db.neo4j import close_neo4j_driver
from app.routers.search import router as search_router

settings = get_settings()
app = FastAPI(title=settings.app_name, debug=settings.debug)
app.include_router(search_router, prefix=settings.api_prefix)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name}


@app.on_event("shutdown")
def shutdown_event():
    close_mongo_client()
    close_neo4j_driver()
