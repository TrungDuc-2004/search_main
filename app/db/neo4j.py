from __future__ import annotations

from functools import lru_cache

from neo4j import GraphDatabase, Driver

from app.core.settings import get_settings


@lru_cache(maxsize=1)
def get_neo4j_driver() -> Driver:
    settings = get_settings()
    return GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )


def close_neo4j_driver() -> None:
    get_neo4j_driver().close()
    get_neo4j_driver.cache_clear()
