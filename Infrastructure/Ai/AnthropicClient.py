import asyncio
import os
from typing import Any

import anthropic


class _AnthropicResponse:
    def __init__(self, text: str) -> None:
        self.text = text


class AnthropicClient:
    def __init__(self) -> None:
        self._client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    async def generate_text(self, prompt: str, model: str = "claude-haiku-4-5-20251001") -> Any:
        return await asyncio.to_thread(self._call, prompt, model)

    def _call(self, prompt: str, model: str) -> _AnthropicResponse:
        message = self._client.messages.create(
            model=model,
            max_tokens=8192,
            temperature=0.4,
            messages=[{"role": "user", "content": prompt}],
        )
        return _AnthropicResponse(message.content[0].text)
