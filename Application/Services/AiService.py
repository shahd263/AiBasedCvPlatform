"""
Service layer for CV generation and output normalization.
Uses Google GenAI to produce ATS-optimized CV JSON from candidate data.
"""

import json

import re
from typing import Any
from Infrastructure.Ai.Gemini_Client import GeminiClient
from Infrastructure.Ai.AnthropicClient import AnthropicClient
from Infrastructure.Ai.Prompts.AutoFillPrompt import AUTO_FILL_PROMPT
from Infrastructure.Ai.Prompts.CoverLetterPrompt import COVER_LETTER_PROMPT
from Infrastructure.Ai.Prompts.CvParserPrompt import CV_PARSER_PROMPT
from Infrastructure.Ai.Prompts.GenerateResumePrompt import CV_GENERATOR_PROMPT
from Infrastructure.Ai.Prompts.SearchQueryPrompt import SEARCH_QUERY_PROMPT
from Application.Exceptions.autofill_errors import NetworkInstabilityError
from Utils.connection_errors import is_connection_error
from Utils.enhance_ai_output import enhance_ai_output
from Utils.form_field_inventory import extract_form_field_inventory, inventory_to_prompt_json
from Utils.get_html_form import get_form_html


class AiService:
    """CV tasks use Gemini; autofill action generation uses Anthropic Claude."""

    def __init__(self, client: GeminiClient, autofill_client: AnthropicClient | None = None):
        self._client = client
        self._autofill_client = autofill_client or client

    async def _extract_response_text(self, response: Any) -> str:
        raw = getattr(response, "text", None) or ""
        if raw:
            return raw
        if hasattr(response, "candidates") and response.candidates:
            parts = getattr(response.candidates[0].content, "parts", None) or []
            if parts and hasattr(parts[0], "text"):
                return parts[0].text
        return ""



    async def generate_cv(self, candidate_data: dict[str, Any]) -> dict[str, Any]:
        """
        Generate ATS-optimized CV JSON from candidate data using GenAI.
        """
        data_str = json.dumps(candidate_data, ensure_ascii=False, indent=2)
        prompt = CV_GENERATOR_PROMPT.replace("{data}", data_str)

        response = await self._client.generate_text(prompt)

        raw_text = await self._extract_response_text(response)
        return await enhance_ai_output(raw_text)


    async def generate_cover_letter(self, cv_data: str, job_description: str) -> dict[str, Any]:
        prompt = COVER_LETTER_PROMPT.replace("{cv_data}", cv_data).replace("{job_description}", job_description)
        response = await self._client.generate_text(prompt=prompt)   
        raw_text = await self._extract_response_text(response)
        return await enhance_ai_output(raw_text)


    async def parse_cv(self, cv_text: str) -> dict[str, Any]:
        prompt = CV_PARSER_PROMPT.replace("{cv_text}", cv_text)
        response = await self._client.generate_text(
            prompt=prompt,
        )
        raw_text = await self._extract_response_text(response)
        return await enhance_ai_output(raw_text)


    async def generate_search_query(self, cv_text: str) -> dict[str, Any]:
        prompt = SEARCH_QUERY_PROMPT.replace("{cvText}", cv_text)
        response = await self._client.generate_text(
            prompt=prompt,
        )
        raw_text = await self._extract_response_text(response)
        return await enhance_ai_output(raw_text)
    



    async def generate_actions_with_llm(self, page, user_data) -> list:
        try:
            form_html = await get_form_html(page)
            if not form_html:
                raise Exception("Failed to get form HTML")

            inventory = await extract_form_field_inventory(page)
            inventory_json = inventory_to_prompt_json(inventory, max_chars=20000)

            user_data_str = (
                user_data
                if isinstance(user_data, str)
                else json.dumps(user_data, ensure_ascii=False)
            )
            # Strip verbose tags — HTML is context-only, inventory has the selectors.
            form_html_clean = re.sub(r"<(script|style|svg|noscript)[^>]*>.*?</\1>", "", form_html, flags=re.DOTALL | re.IGNORECASE)
            form_html_clean = re.sub(r"<!--.*?-->", "", form_html_clean, flags=re.DOTALL)
            form_html_clean = re.sub(r"\s{2,}", " ", form_html_clean)
            form_html_truncated = form_html_clean[:12000] + ("\n<!-- truncated -->" if len(form_html_clean) > 12000 else "")
            prompt = (
                AUTO_FILL_PROMPT.replace("{form_html}", form_html_truncated)
                .replace("{user_data}", user_data_str)
                .replace("{field_inventory}", inventory_json)
            )

            response_obj = await self._autofill_client.generate_text(prompt)
        except Exception as e:
            if is_connection_error(e):
                raise NetworkInstabilityError(
                    "Could not reach the AI service or the form page (connection interrupted). "
                    "Please check your network and try again."
                ) from e
            raise

        raw_text = await self._extract_response_text(response_obj)
        raw_text = raw_text.strip()
        # Try direct parse first
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError:
            pass
        # Strip markdown fences (```json ... ``` or ``` ... ```)
        cleaned = re.sub(r"```(?:json)?\s*", "", raw_text).strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass
        # Extract the first JSON array from anywhere in the response
        match = re.search(r"\[.*\]", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        raise Exception(f"Failed to parse AI response: {raw_text[:200]}")



  
