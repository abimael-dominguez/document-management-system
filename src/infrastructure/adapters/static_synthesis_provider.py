"""Deterministic fallback synthesis provider for local demos and tests."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from src.application.dtos.search_level3_dto import SearchLevel3SynthesisPromptDto
from src.application.interfaces.synthesis_provider import SynthesisProvider


class StaticSynthesisProvider(SynthesisProvider):
    """Create a concise memo without calling an external model.

    This adapter keeps local development functional when OPENAI_API_KEY is not
    configured. It is intentionally simple and still cites only the safe evidence
    embedded in the application-built prompt.
    """

    def synthesize(self, *, request: SearchLevel3SynthesisPromptDto) -> str:
        """Return a deterministic memo from the safe evidence JSON payload."""

        payload = self._payload_from_prompt(request.user_prompt)
        documents = payload.get("visible_documents", [])
        reviews = payload.get("review_insights", [])
        sections = payload.get("required_sections", [])
        user_prompt = payload.get("user_prompt", "la solicitud actual")
        if not documents:
            return (
                "## Evidencia insuficiente\n\n"
                "No hay documentos visibles suficientes para redactar una síntesis citada."
            )

        primary = documents[0]
        citation = primary.get("citation_id", primary.get("doc_id", "DOC"))
        title = primary.get("title", "Documento")
        summary = primary.get("safe_summary") or "Sin resumen autorizado disponible."
        review_copy = self._review_copy(reviews=reviews, doc_id=primary.get("doc_id"))
        lines = [
            f"## Memo consultivo sobre {user_prompt}",
            "",
            f"**Documento ancla:** {title} [{citation}].",
            "",
            "### Conclusión ejecutiva",
            (
                "Recomiendo usar la evidencia autorizada como punto de partida, "
                "validar el alcance con el equipo responsable y solicitar acceso a "
                "cualquier documento bloqueado que pueda cambiar la decisión."
            ),
            "",
            "### Recomendación",
            f"Usa la evidencia recuperada como punto de partida y valida alcance con el equipo responsable [{citation}].",
            "",
            "### Nivel de confianza",
            "Medio. La recomendación usa contenido autorizado, pero debe validarse contra documentos específicos del caso antes de decidir.",
            "",
            "### Mapa de evidencia",
            (
                f"Evidencia fuerte/autorizada: {title} [{citation}]. "
                "Evidencia limitada por permisos: tratar solo como candidata según "
                "metadata permitida."
            ),
            "",
            "### Evidencia a favor",
            f"{summary} [{citation}].",
            "",
            "### Riesgos / restricciones",
            "La síntesis se limita a documentos visibles y a metadata permitida; cualquier contenido no disponible por permisos debe solicitarse antes de usarse.",
            "",
            "### Gobierno y acceso",
            "Las señales de sensibilidad, cumplimiento, fuente o ciclo de vida deben tratarse como restricciones de gobierno documental.",
            "",
            "### Qué dicen las reviews",
            review_copy,
        ]
        missing_sections = [
            section
            for section in sections
            if not any(section.lower() in line.lower() for line in lines)
        ]
        for section in missing_sections:
            lines.extend(["", f"### {section}", f"No hay señales suficientes para ampliar esta sección con evidencia segura [{citation}]."])
        return "\n".join(lines)

    def stream_synthesize(
        self,
        *,
        request: SearchLevel3SynthesisPromptDto,
    ) -> Iterator[str]:
        """Yield deterministic paragraph chunks for local streaming demos."""

        memo = self.synthesize(request=request)
        paragraphs = memo.split("\n\n")
        for index, paragraph in enumerate(paragraphs):
            suffix = "\n\n" if index < len(paragraphs) - 1 else ""
            yield f"{paragraph}{suffix}"

    def _payload_from_prompt(self, user_prompt: str) -> dict[str, Any]:
        marker = "\n\n"
        _, _, payload_text = user_prompt.partition(marker)
        if not payload_text:
            return {}
        try:
            parsed = json.loads(payload_text)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def _review_copy(self, *, reviews: Any, doc_id: Any) -> str:
        if not isinstance(reviews, list):
            return "Sin señales de usuarios disponibles."
        for review in reviews:
            if not isinstance(review, dict) or review.get("doc_id") != doc_id:
                continue
            if review.get("review_count", 0) <= 0:
                return "Sin señales de usuarios disponibles."
            summary = review.get("summary_text") or "Hay reviews disponibles sin resumen consolidado."
            rating = review.get("avg_rating", 0)
            count = review.get("review_count", 0)
            return f"{summary} Rating promedio {rating} con {count} review(s)."
        return "Sin señales de usuarios disponibles."
