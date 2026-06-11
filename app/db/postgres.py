from __future__ import annotations

import asyncpg

from app.core.settings import get_settings


async def get_postgres_pool() -> asyncpg.Pool:
    settings = get_settings()
    return await asyncpg.create_pool(settings.postgres_dsn, min_size=1, max_size=5)
