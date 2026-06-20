"""OpenAI Structured Outputs adapter for Search Level 1 intent parsing."""

from __future__ import annotations

from src.application.dtos.catalog_context_dto import CatalogContextDto
from src.application.dtos.search_intent_dto import SearchIntentDto
from src.application.interfaces.intent_parser import IntentParser
from src.infrastructure.llm_providers.search_intent_prompt import build_search_intent_prompt


class OpenAIIntentParser(IntentParser):
    """Parse prompts using OpenAI Structured Outputs and a Pydantic schema."""

    def __init__(self, *, api_key: str, base_url: str | None = None) -> None:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("Install openai to use OpenAIIntentParser.") from exc

        self._client = OpenAI(api_key=api_key, base_url=base_url)

    def parse(self, *, prompt: str, catalog: CatalogContextDto, model: str) -> SearchIntentDto:
        """Return a schema-validated intent without generating query code."""

        response = self._client.responses.parse(
            model=model,
            input=build_search_intent_prompt(prompt=prompt, catalog=catalog),
            text_format=SearchIntentDto,
        )
        for output in response.output:
            if output.type != "message":
                continue
            for item in output.content:
                if getattr(item, "type", None) == "refusal":
                    raise RuntimeError(item.refusal)
                parsed = getattr(item, "parsed", None)
                if parsed:
                    return parsed
        raise RuntimeError("OpenAI response did not include a parsed SearchIntentDto.")
