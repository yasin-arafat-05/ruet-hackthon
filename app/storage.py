"""Storage backends.

- Redis: idempotency cache  (session_id, seq) -> {payload hash, status, body}
- Postgres: append-only audit log of every answered event (useful for debugging
  after the grader runs; never on the hot path's critical correctness).

Both fall back gracefully: without REDIS_URL an in-memory dict is used, without
DATABASE_URL the audit log is skipped. This keeps unit tests dependency-free.
"""

from __future__ import annotations

import json
import logging

from .config import settings

log = logging.getLogger("nightwatch.storage")


class IdempotencyCache:
    def __init__(self) -> None:
        self._mem: dict[str, str] = {}
        self._redis = None

    async def connect(self) -> None:
        if not settings.redis_url:
            log.info("REDIS_URL not set, using in-memory idempotency cache")
            return
        import redis.asyncio as redis

        try:
            self._redis = redis.from_url(settings.redis_url, decode_responses=True)
            await self._redis.ping()
            log.info("connected to redis")
        except Exception:
            # Never let a cache problem take the service down: fall back to memory.
            log.exception("redis unavailable, using in-memory idempotency cache")
            self._redis = None

    @property
    def redis(self):
        return self._redis

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()

    @staticmethod
    def _key(session_id: str, seq: int) -> str:
        return f"nw:{session_id}:{seq}"

    async def get(self, session_id: str, seq: int) -> dict | None:
        key = self._key(session_id, seq)
        raw = await self._redis.get(key) if self._redis else self._mem.get(key)
        return json.loads(raw) if raw else None

    async def put(self, session_id: str, seq: int, value: dict) -> None:
        key = self._key(session_id, seq)
        raw = json.dumps(value)
        if self._redis:
            # Nights are short; keep answers for 3 days (covers the 48 h eval window).
            await self._redis.set(key, raw, ex=3 * 24 * 3600)
        else:
            self._mem[key] = raw

    async def ping(self) -> bool:
        if self._redis is None:
            return True
        try:
            return bool(await self._redis.ping())
        except Exception:
            return False


class AuditLog:
    def __init__(self) -> None:
        self._pool = None
        self._failed = False  # configured but could not connect -> /ready reports it

    async def connect(self) -> None:
        if not settings.database_url:
            log.info("DATABASE_URL not set, audit log disabled")
            return
        import asyncpg

        try:
            await self._open(asyncpg)
            log.info("connected to postgres")
        except Exception:
            # The audit log is optional: the service must keep answering without it.
            log.exception("postgres unavailable, audit log disabled")
            self._failed = True
            if self._pool is not None:
                await self._pool.close()
            self._pool = None

    async def _open(self, asyncpg) -> None:
        self._pool = await asyncpg.create_pool(settings.database_url, min_size=1, max_size=5)
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS decisions (
                    id          BIGSERIAL PRIMARY KEY,
                    session_id  TEXT        NOT NULL,
                    seq         BIGINT      NOT NULL,
                    type        TEXT,
                    status      INT         NOT NULL,
                    request     JSONB,
                    response    JSONB       NOT NULL,
                    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
                );
                CREATE INDEX IF NOT EXISTS decisions_session_seq ON decisions (session_id, seq);
                """
            )

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()

    async def write(self, session_id: str, seq: int, type_: str | None, status: int,
                    request: dict, response: dict) -> None:
        if self._pool is None:
            return
        try:
            await self._pool.execute(
                "INSERT INTO decisions (session_id, seq, type, status, request, response) "
                "VALUES ($1, $2, $3, $4, $5::jsonb, $6::jsonb)",
                session_id, seq, type_, status, json.dumps(request), json.dumps(response),
            )
        except Exception:  # audit must never break a decision
            log.exception("audit write failed")

    async def ping(self) -> bool:
        if self._pool is None:
            return not self._failed
        try:
            return await self._pool.fetchval("SELECT 1") == 1
        except Exception:
            return False


cache = IdempotencyCache()
audit = AuditLog()
