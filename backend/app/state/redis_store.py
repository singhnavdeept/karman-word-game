import json
import time
from collections import defaultdict
from typing import Protocol

from redis.asyncio import Redis


class LiveStateStore(Protocol):
    async def increment_answer_count(
        self, day_date: str, prompt_id: str, normalized_answer: str
    ) -> tuple[int, int]:
        """Increment answer count and total prompt submissions; return (answer_count, total_count)."""
        ...

    async def get_answer_counts(
        self, day_date: str, prompt_id: str, normalized_answer: str
    ) -> tuple[int, int]:
        """Return (answer_count, total_count) without mutating."""
        ...

    async def check_rate_limit(self, key: str, limit: int, window_seconds: int) -> bool:
        """Return True if allowed, False if rate-limited."""
        ...

    async def get_cached_verdict(self, cache_key: str) -> dict | None:
        ...

    async def set_cached_verdict(self, cache_key: str, verdict: dict, ttl_seconds: int = 86400) -> None:
        ...

    async def close(self) -> None:
        ...


class RedisStateStore:
    """Redis-backed live state for answer counts, rate limits, and validation verdict cache."""

    def __init__(self, redis_url: str) -> None:
        self._redis = Redis.from_url(redis_url, decode_responses=True)

    @property
    def client(self) -> Redis:
        return self._redis

    async def increment_answer_count(
        self, day_date: str, prompt_id: str, normalized_answer: str
    ) -> tuple[int, int]:
        ans_key = f"karman:counts:{day_date}:{prompt_id}"
        tot_key = f"karman:totals:{day_date}:{prompt_id}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.hincrby(ans_key, normalized_answer, 1)
            pipe.incr(tot_key)
            pipe.expire(ans_key, 60 * 60 * 48)
            pipe.expire(tot_key, 60 * 60 * 48)
            res = await pipe.execute()
        return int(res[0]), int(res[1])

    async def get_answer_counts(
        self, day_date: str, prompt_id: str, normalized_answer: str
    ) -> tuple[int, int]:
        ans_key = f"karman:counts:{day_date}:{prompt_id}"
        tot_key = f"karman:totals:{day_date}:{prompt_id}"
        ans_raw, tot_raw = await self._redis.hget(ans_key, normalized_answer), await self._redis.get(
            tot_key
        )
        return int(ans_raw or 0), int(tot_raw or 0)

    async def check_rate_limit(self, key: str, limit: int, window_seconds: int) -> bool:
        rl_key = f"karman:rl:{key}"
        count = await self._redis.incr(rl_key)
        if count == 1:
            await self._redis.expire(rl_key, window_seconds)
        return int(count) <= limit

    async def get_cached_verdict(self, cache_key: str) -> dict | None:
        raw = await self._redis.get(f"karman:val:{cache_key}")
        if not raw:
            return None
        return json.loads(raw)

    async def set_cached_verdict(
        self, cache_key: str, verdict: dict, ttl_seconds: int = 86400
    ) -> None:
        await self._redis.set(f"karman:val:{cache_key}", json.dumps(verdict), ex=ttl_seconds)

    async def close(self) -> None:
        await self._redis.aclose()


class InMemoryStateStore:
    """Deterministic in-memory live state store for tests and offline local dev."""

    def __init__(self) -> None:
        self._counts: dict[tuple[str, str, str], int] = defaultdict(int)
        self._totals: dict[tuple[str, str], int] = defaultdict(int)
        self._rate_limits: dict[str, list[float]] = defaultdict(list)
        self._verdicts: dict[str, tuple[float, dict]] = {}

    async def increment_answer_count(
        self, day_date: str, prompt_id: str, normalized_answer: str
    ) -> tuple[int, int]:
        self._counts[(day_date, prompt_id, normalized_answer)] += 1
        self._totals[(day_date, prompt_id)] += 1
        return (
            self._counts[(day_date, prompt_id, normalized_answer)],
            self._totals[(day_date, prompt_id)],
        )

    async def get_answer_counts(
        self, day_date: str, prompt_id: str, normalized_answer: str
    ) -> tuple[int, int]:
        return (
            self._counts[(day_date, prompt_id, normalized_answer)],
            self._totals[(day_date, prompt_id)],
        )

    async def check_rate_limit(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        bucket = [ts for ts in self._rate_limits[key] if now - ts < window_seconds]
        if len(bucket) >= limit:
            self._rate_limits[key] = bucket
            return False
        bucket.append(now)
        self._rate_limits[key] = bucket
        return True

    async def get_cached_verdict(self, cache_key: str) -> dict | None:
        item = self._verdicts.get(cache_key)
        if not item:
            return None
        expires_at, verdict = item
        if time.monotonic() > expires_at:
            self._verdicts.pop(cache_key, None)
            return None
        return verdict

    async def set_cached_verdict(
        self, cache_key: str, verdict: dict, ttl_seconds: int = 86400
    ) -> None:
        self._verdicts[cache_key] = (time.monotonic() + ttl_seconds, verdict)

    async def close(self) -> None:
        return None
