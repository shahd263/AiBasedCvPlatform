import asyncio
from typing import Any

from google.genai import Client, types

from Core.config import settings


class GeminiClient:
    def __init__(self) -> None:
        self.client = Client(api_key=settings.GEMINI_API_KEY)

    async def generate_text(self, prompt: str, model: str = "gemini-2.5-flash-lite") -> Any:
        """
        Generate text using Google Gemini.

        Always uses the sync client via asyncio.to_thread. Using ``async with self.client.aio``
        per call closes the underlying HTTP client when the block exits; a second call on the
        same ``Client`` instance then raises: "Cannot send a request, as the client has been closed."
        """
        return await asyncio.to_thread(
            self.client.models.generate_content,
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.4,
                max_output_tokens=8192,
            ),
        )