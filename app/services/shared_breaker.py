"""Redis circuit state with a single leased recovery probe."""

from dataclasses import dataclass
from threading import Lock
from uuid import uuid4

from redis.exceptions import RedisError

from app.services.circuit_breaker import CircuitBreaker

_ADMIT = """
local time = redis.call('TIME')
local now = tonumber(time[1]) * 1000 + math.floor(tonumber(time[2]) / 1000)
local state = redis.call('HGET', KEYS[1], 'state')
if not state then
  redis.call('HSET', KEYS[1], 'state', 'closed', 'epoch', ARGV[2])
  redis.call('EXPIRE', KEYS[1], 86400)
  return ARGV[2]
end
if state == 'closed' then
  return redis.call('HGET', KEYS[1], 'epoch')
end
local deadline = tonumber(redis.call('HGET', KEYS[1], 'deadline')) or 0
if deadline > now then
  return false
end
redis.call('HSET', KEYS[1], 'state', 'half_open', 'deadline', now + ARGV[1], 'epoch', ARGV[2])
redis.call('EXPIRE', KEYS[1], 86400)
return ARGV[2]
"""

_FINISH = """
if redis.call('HGET', KEYS[1], 'epoch') ~= ARGV[1] then return 0 end
local state = redis.call('HGET', KEYS[1], 'state')
if state == 'open' then return 0 end
if ARGV[2] == 'ok' then
  if state == 'half_open' then
    redis.call('HSET', KEYS[1], 'epoch', ARGV[3])
  end
  redis.call('HSET', KEYS[1], 'state', 'closed', 'failures', 0)
else
  local failures = redis.call('HINCRBY', KEYS[1], 'failures', 1)
  if state == 'half_open' or failures >= tonumber(ARGV[4]) then
    local time = redis.call('TIME')
    local now = tonumber(time[1]) * 1000 + math.floor(tonumber(time[2]) / 1000)
    redis.call('HSET', KEYS[1], 'state', 'open', 'deadline', now + ARGV[5], 'epoch', ARGV[3])
  end
end
redis.call('EXPIRE', KEYS[1], 86400)
return 1
"""


@dataclass(frozen=True)
class Admission:
    epoch: str | None


class LocalBreaker:
    def __init__(self, breaker: CircuitBreaker):
        self.breaker = breaker
        self.lock = Lock()

    def admit(self) -> Admission | None:
        with self.lock:
            return Admission(None) if self.breaker.allow_request() else None

    def finish(self, admission: Admission, success: bool) -> None:
        with self.lock:
            if success:
                self.breaker.record_success()
            else:
                self.breaker.record_failure()


class RedisBreaker:
    def __init__(self, redis, key: str, fallback: LocalBreaker, probe_seconds: int):
        self.redis = redis
        self.key = key
        self.fallback = fallback
        self.probe_ms = probe_seconds * 1000

    def admit(self) -> Admission | None:
        try:
            epoch = self.redis.eval(_ADMIT, 1, self.key, self.probe_ms, uuid4().hex)
        except RedisError:
            return self.fallback.admit()
        return Admission(epoch) if epoch else None

    def finish(self, admission: Admission, success: bool) -> None:
        if admission.epoch is None:
            self.fallback.finish(admission, success)
            return
        try:
            self.redis.eval(
                _FINISH,
                1,
                self.key,
                admission.epoch,
                "ok" if success else "error",
                uuid4().hex,
                self.fallback.breaker.failure_threshold,
                int(self.fallback.breaker.recovery_timeout * 1000),
            )
        except RedisError:
            self.fallback.finish(Admission(None), success)
