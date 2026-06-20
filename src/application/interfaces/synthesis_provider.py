"""Application port for Search Level 3 synthesis providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator

from src.application.dtos.search_level3_dto import SearchLevel3SynthesisPromptDto


class SynthesisProvider(ABC):
    """Generate a memo from a safe, prebuilt synthesis prompt."""

    @abstractmethod
    def synthesize(self, *, request: SearchLevel3SynthesisPromptDto) -> str:
        """Return markdown grounded only in the supplied evidence prompt."""

    def stream_synthesize(
        self,
        *,
        request: SearchLevel3SynthesisPromptDto,
    ) -> Iterator[str]:
        """Yield markdown chunks grounded only in the supplied evidence prompt.

        Providers that do not support streaming can safely fall back to a single
        chunk. The application still builds the same safe evidence packet before
        this method is called.
        """

        yield self.synthesize(request=request)
