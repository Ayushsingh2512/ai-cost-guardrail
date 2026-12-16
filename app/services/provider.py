"""Provider boundary and the Gemini implementation."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, Protocol

import httpx

from app.core.model_registry import MODEL_REGISTRY

ProviderError = Literal["rate_limit", "timeout", "server", "network", "unknown"]


@dataclass(frozen=True)
class ProviderUsage:
    prompt: Any
    completion: Any
    thinking: Any
    total: Any


class Provider(Protocol):
    async def generate(self, **request: Any) -> Any: ...
    async def count(self, **request: Any) -> Any: ...
    def embed(self, **request: Any) -> Any: ...
    def count_sync(self, **request: Any) -> Any: ...
    def usage(self, response: Any) -> ProviderUsage: ...
    def error_kind(self, error: Exception) -> tuple[ProviderError, int | None]: ...
    def pricing(self, model: str) -> tuple[Decimal, Decimal]: ...


class GeminiProvider:
    embedding_price = Decimal("0.15")

    def __init__(self, client: Any):
        self.client = client

    async def generate(self, **request):
        return await self.client.aio.models.generate_content(**request)

    async def count(self, **request):
        return await self.client.aio.models.count_tokens(**request)

    def embed(self, **request):
        return self.client.models.embed_content(**request)

    def count_sync(self, **request):
        return self.client.models.count_tokens(**request)

    def usage(self, response: Any) -> ProviderUsage:
        metadata = getattr(response, "usage_metadata", None)
        return ProviderUsage(
            prompt=getattr(metadata, "prompt_token_count", None),
            completion=getattr(metadata, "candidates_token_count", None),
            thinking=getattr(metadata, "thoughts_token_count", None),
            total=getattr(metadata, "total_token_count", None),
        )

    @staticmethod
    def error_kind(error: Exception) -> tuple[ProviderError, int | None]:
        code = getattr(error, "code", None)
        if code is None:
            code = getattr(error, "status_code", None)
        if code == 429:
            return "rate_limit", code
        if isinstance(error, (TimeoutError, httpx.TimeoutException)):
            return "timeout", None
        if isinstance(code, int) and 500 <= code < 600:
            return "server", code
        if isinstance(error, (ConnectionError, httpx.RequestError)):
            return "network", None
        return "unknown", None

    def pricing(self, model: str) -> tuple[Decimal, Decimal]:
        if model == "gemini-embedding-001":
            return self.embedding_price, Decimal(0)
        config = MODEL_REGISTRY[model]
        return config.input_per_1m, config.output_per_1m


def gemini_provider(client: Any) -> Provider:
    # Legacy callers and tests can still pass google-genai clients.
    return client if isinstance(client, GeminiProvider) else GeminiProvider(client)
