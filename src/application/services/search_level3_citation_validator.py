"""Validate generated SL3 citations against the evidence packet."""

from __future__ import annotations

import re

from src.application.dtos.search_level2_evidence_dto import SearchLevel2EvidencePacketDto
from src.application.dtos.search_level3_dto import SearchLevel3CitationValidationDto


class SearchLevel3CitationValidator:
    """Ensure the memo only cites documents present in the safe evidence packet."""

    _CITATION_PATTERN = re.compile(r"\[([A-Za-z0-9_\-:.]+)\]")

    def validate(
        self,
        *,
        answer_markdown: str,
        evidence: SearchLevel2EvidencePacketDto,
    ) -> SearchLevel3CitationValidationDto:
        """Return generated citations and any citation IDs not in evidence."""

        allowed = {citation.citation_id for citation in evidence.citations}
        generated = []
        for match in self._CITATION_PATTERN.finditer(answer_markdown):
            citation_id = match.group(1)
            if citation_id not in generated:
                generated.append(citation_id)
        return SearchLevel3CitationValidationDto(
            generated_citation_ids=generated,
            missing_citation_ids=[
                citation_id
                for citation_id in generated
                if citation_id not in allowed
            ],
        )
