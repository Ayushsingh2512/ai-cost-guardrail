from redis.exceptions import RedisError

from app.core.model_registry import MODEL_REGISTRY


class RateLimitExceeded(Exception):
    pass


_TENANT_COUNTER = """
local count = redis.call("INCR", KEYS[1])
if redis.call("TTL", KEYS[1]) < 0 then
  redis.call("EXPIRE", KEYS[1], ARGV[1])
end
return count
"""

_KEYED_COUNTERS = """
for i = 1, 2 do
  if redis.call("TTL", KEYS[i]) == -1 then
    redis.call("EXPIRE", KEYS[i], ARGV[1])
  end
  if tonumber(redis.call("GET", KEYS[i]) or "0") >= tonumber(ARGV[i+1]) then
    return i
  end
end
for i = 1, 2 do
  local count = redis.call("INCR", KEYS[i])
  if count == 1 then redis.call("EXPIRE", KEYS[i], ARGV[1]) end
end
return 0
"""


class GuardrailService:
    def check_token_limit(
        self,
        max_tokens: int,
        model: str | None = None,
    ) -> None:
        """
        Validate the requested output-token limit.

        When a model is supplied, use that model's configured limit.
        The optional model argument keeps the service backwards-compatible
        with existing direct unit tests.
        """
        if max_tokens < 0:
            raise ValueError(f"max_tokens ({max_tokens}) cannot be negative")

        if model is None:
            allowed_limit = 2000
        else:
            model_config = MODEL_REGISTRY.get(model)

            if model_config is None:
                raise ValueError(
                    f"Model '{model}' is not allowed. "
                    f"Allowed models: {list(MODEL_REGISTRY)}"
                )

            allowed_limit = model_config.max_output_tokens

        if max_tokens > allowed_limit:
            raise ValueError(
                f"max_tokens ({max_tokens}) exceeds allowed limit "
                f"of {allowed_limit} for model '{model}'"
                if model is not None
                else f"max_tokens ({max_tokens}) exceeds "
                f"allowed limit of {allowed_limit}"
            )

    def check_model_policy(self, model: str) -> None:
        if model not in MODEL_REGISTRY:
            raise ValueError(
                f"Model '{model}' is not allowed. "
                f"Allowed models: {list(MODEL_REGISTRY)}"
            )

    def check_rate_limit(
        self,
        redis_client,
        tenant_id: int,
        limit: int = 30,
        window_seconds: int = 60,
        *,
        key_id: int | None = None,
        key_limit: int | None = None,
    ) -> None:
        key = f"ratelimit:{tenant_id}"

        try:
            if key_id is not None:
                if key_limit is None:
                    raise ValueError("Key limit is required for gateway keys")
                result = redis_client.eval(
                    _KEYED_COUNTERS,
                    2,
                    key,
                    f"{{{key}}}:key:{key_id}",
                    window_seconds,
                    limit,
                    key_limit,
                )
                if result:
                    raise RateLimitExceeded("Gateway request rate limit exceeded")
                return
            current_count = redis_client.eval(_TENANT_COUNTER, 1, key, window_seconds)
        except RedisError as exc:
            raise RuntimeError("Rate limiting service is unavailable") from exc

        if current_count > limit:
            raise RateLimitExceeded(
                f"Rate limit exceeded: {limit} requests per {window_seconds}s"
            )


guardrail_service = GuardrailService()
