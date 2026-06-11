from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load env files in the same style as the migration scripts.
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
for env_path in (
    BACKEND_DIR / ".env",
    PROJECT_ROOT / ".env",
    BACKEND_DIR / "app" / "core" / "config.env",
):
    if env_path.exists():
        load_dotenv(env_path, override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=False)

    app_name: str = "AG STEM Search API"
    api_prefix: str = "/api"
    debug: bool = True

    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "stem_learning"
    mongo_topic_bag_collection: str = "topic_bags"
    mongo_vector_index: str = "topic_bag_vector_index"
    mongo_vector_path: str = "embedding"

    search_vector_backend: Literal["atlas", "local"] = "local"
    search_top_k: int = Field(default=10, ge=1, le=100)
    search_num_candidates: int = Field(default=100, ge=10, le=10000)
    search_local_scan_limit: int = Field(default=5000, ge=1)
    search_min_vector_score: float = Field(default=0.0, ge=-1.0, le=1.0)

    # Join MongoDB search results back to Neo4j.
    # auto: prefer Neo4j node.mongo_id, fallback to *_id.
    # mongo_id: match only by Neo4j node.mongo_id.
    # id: match only by Neo4j node topic_id/document_id.
    search_neo4j_join_mode: Literal["auto", "mongo_id", "id"] = "auto"
    search_mongo_id_fields: str = "_id,map_id,mongo_id"

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "12345678"
    neo4j_database: str = "neo4j"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "postgres"
    postgres_password: str = "12345678"
    postgres_db: str = "stem_learning_pg"
    search_use_postgres_fallback: bool = False

    search_embedding_model: str = "intfloat/multilingual-e5-base"
    search_embedding_dim: int = 768
    search_device: str = "cpu"

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
