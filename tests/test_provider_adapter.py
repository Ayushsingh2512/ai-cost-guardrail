from decimal import Decimal

import httpx
import pytest

from app.services.provider import GeminiProvider, gemini_provider
from app.stub import Stub


@pytest.mark.asyncio
async def test_gemini_adapter_uses_existing_sdk_contract_and_prices():
    adapter = gemini_provider(Stub())
    assert (await adapter.count(model="test", contents="query")).total_tokens == 10
    reply = await adapter.generate(model="test", contents="query")
    assert adapter.usage(reply).completion == 20
    assert adapter.usage(object()).prompt is None
    assert adapter.pricing("gemini-3-flash-preview") == (
        Decimal("0.50"),
        Decimal("3.00"),
    )
    assert adapter.pricing("gemini-embedding-001") == (Decimal("0.15"), Decimal(0))
    with pytest.raises(KeyError):
        adapter.pricing("unsupported-model")


def test_gemini_provider_error_mapping():
    assert GeminiProvider.error_kind(httpx.ReadTimeout("private details")) == (
        "timeout",
        None,
    )
    assert GeminiProvider.error_kind(ConnectionError()) == ("network", None)
