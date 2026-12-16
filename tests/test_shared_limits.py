from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError

from app.services.circuit_breaker import CircuitBreaker
from app.services.guardrail import RateLimitExceeded, guardrail_service
from app.services.redis_client import get_redis_client
from app.services.shared_breaker import LocalBreaker, RedisBreaker


def test_shared_breaker_tracks_one_probe_and_ignores_stale_completion():
    redis = get_redis_client()
    key = "tests:breaker:" + uuid4().hex
    first, second = [
        RedisBreaker(redis, key, LocalBreaker(CircuitBreaker(failure_threshold=2)), 60)
        for _ in range(2)
    ]
    try:
        stale = first.admit()
        assert stale is not None
        for breaker in (first, second):
            admission = breaker.admit()
            assert admission is not None
            breaker.finish(admission, False)
        assert first.admit() is None
        first.finish(stale, True)
        assert second.admit() is None

        redis.hset(key, "deadline", 0)
        with ThreadPoolExecutor(max_workers=8) as pool:
            permits = list(
                pool.map(lambda i: (first if i % 2 else second).admit(), range(12))
            )
        issued = [permit for permit in permits if permit is not None]
        assert len(issued) == 1
        first.finish(issued[0], False)
        assert second.admit() is None

        redis.hset(key, "deadline", 0)
        abandoned = second.admit()
        assert abandoned is not None
        redis.hset(key, "deadline", 0)
        survivor = first.admit()
        assert survivor is not None
        second.finish(abandoned, True)
        assert second.admit() is None
        first.finish(survivor, True)
        assert second.admit() is not None
    finally:
        redis.delete(key)


def test_redis_unavailable_circuit_fallback_and_rate_limit_closed():
    class Unavailable:
        def eval(self, *args):
            raise ConnectionError("offline")

    client = Unavailable()
    breaker = RedisBreaker(client, "breaker", LocalBreaker(CircuitBreaker(1)), 60)
    permit = breaker.admit()
    assert permit is not None
    breaker.finish(permit, False)
    assert breaker.admit() is None
    with pytest.raises(RuntimeError, match="Rate limiting service is unavailable"):
        guardrail_service.check_rate_limit(client, 17, key_id=20, key_limit=2)


def test_redis_key_and_tenant_limits_are_atomic_across_workers():
    redis = get_redis_client()
    tenant = uuid4().int
    tenant_key = f"ratelimit:{tenant}"

    def request(key_id):
        try:
            guardrail_service.check_rate_limit(
                redis, tenant, limit=9, window_seconds=60, key_id=key_id, key_limit=4
            )
        except RateLimitExceeded:
            return False
        return True

    try:
        with ThreadPoolExecutor(max_workers=12) as pool:
            assert sum(pool.map(request, [1] * 24)) == 4
            assert sum(pool.map(request, [2, 3] * 12)) == 5
        assert redis.get(tenant_key) == "9"
        assert 0 < redis.ttl(tenant_key) <= 60
        assert 0 < redis.ttl(f"{{{tenant_key}}}:key:1") <= 60
    finally:
        redis.delete(
            tenant_key, *(f"{{{tenant_key}}}:key:{index}" for index in (1, 2, 3))
        )
