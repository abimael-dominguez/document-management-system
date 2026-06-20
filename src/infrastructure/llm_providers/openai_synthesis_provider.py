"""OpenAI adapter for Search Level 3 consultative synthesis."""

from __future__ import annotations

from collections.abc import Iterator

from src.application.dtos.search_level3_dto import SearchLevel3SynthesisPromptDto
from src.application.interfaces.synthesis_provider import SynthesisProvider


class OpenAISynthesisProvider(SynthesisProvider):
    """Generate a cited memo with OpenAI Responses API."""

    def __init__(self, *, api_key: str, base_url: str | None = None) -> None:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("Install openai to use OpenAISynthesisProvider.") from exc

        self._client = OpenAI(api_key=api_key, base_url=base_url)

    def synthesize(self, *, request: SearchLevel3SynthesisPromptDto) -> str:
        """Return markdown synthesized only from the safe prompt payload."""

        response = self._client.responses.create(
            model=request.model or "gpt-5.5",
            input=[
                {
                    "role": "system",
                    "content": request.system_prompt,
                },
                {
                    "role": "user",
                    "content": request.user_prompt,
                },
            ],
        )
        return response.output_text

    def stream_synthesize(
        self,
        *,
        request: SearchLevel3SynthesisPromptDto,
    ) -> Iterator[str]:
        """Yield markdown chunks from OpenAI after the safe prompt is built."""

        stream_method = getattr(self._client.responses, "stream", None)
        if stream_method is None:
            yield self.synthesize(request=request)
            return

        with stream_method(
            model=request.model or "gpt-5.5",
            input=[
                {
                    "role": "system",
                    "content": request.system_prompt,
                },
                {
                    "role": "user",
                    "content": request.user_prompt,
                },
            ],
        ) as stream:
            for event in stream:
                if event.type == "response.output_text.delta" and event.delta:
                    yield event.delta
