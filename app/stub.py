"""Offline chat provider used only for development and test fixtures."""

from types import SimpleNamespace


class Stub:
    def __init__(self):
        self.aio = SimpleNamespace(models=self)

    async def count_tokens(self, **kwargs):
        return SimpleNamespace(total_tokens=10)

    async def generate_content(self, **kwargs):
        return SimpleNamespace(
            text="Metered test response",
            usage_metadata=SimpleNamespace(
                prompt_token_count=10,
                thoughts_token_count=0,
                candidates_token_count=20,
                total_token_count=30,
            ),
        )
