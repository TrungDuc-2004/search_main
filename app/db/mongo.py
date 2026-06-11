from __future__ import annotations

from functools import lru_cache

from pymongo import MongoClient
from pymongo.database import Database

from app.core.settings import get_settings


@lru_cache(maxsize=1)
def get_mongo_client() -> MongoClient:
    settings = get_settings()
    return MongoClient(settings.mongo_uri)


def get_mongo_db() -> Database:
    settings = get_settings()
    return get_mongo_client()[settings.mongo_db]


def close_mongo_client() -> None:
    get_mongo_client().close()
    get_mongo_client.cache_clear()
