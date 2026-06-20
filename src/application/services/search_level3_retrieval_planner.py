"""Build mode-aware Search Level 3 retrieval prompts."""

from __future__ import annotations

from src.application.dtos.search_level3_dto import (
    SearchLevel3Mode,
    SearchLevel3RetrievalPlanDto,
)


class SearchLevel3RetrievalPlanner:
    """Create deterministic, auditable retrieval prompts for SL3 modes.

    The synthesis prompt remains the user's original wording. This planner only
    adapts the upstream SL2 retrieval prompt so executive discovery modes have
    enough corpus vocabulary to find citable documents.
    """

    VERSION = "search_level3_retrieval_planner_v1"

    _MODE_TERMS: dict[SearchLevel3Mode, tuple[str, ...]] = {
        "po_discovery": (
            "producto",
            "hipotesis",
            "experimento",
            "beneficios",
            "riesgos",
            "requisitos",
            "canales",
            "usuarios",
            "operacion",
        ),
        "architecture_technology": (
            "canales digitales",
            "app",
            "banca en linea",
            "integracion",
            "operacion",
            "dependencias",
            "restricciones",
            "servicios digitales",
            "sucursal",
            "cajeros",
        ),
        "finance_executive": (
            "costos",
            "comisiones",
            "saldo minimo",
            "GAT",
            "vigencia",
            "riesgo economico",
            "operacion",
            "contratacion",
            "condiciones",
        ),
        "sales_executive": (
            "beneficios",
            "segmentos",
            "requisitos",
            "casos de uso",
            "canales",
            "objeciones",
            "contratacion",
            "clientes",
            "producto",
        ),
        "cybersecurity": (
            "sensibilidad",
            "permisos",
            "cumplimiento",
            "cifrado",
            "exposicion externa",
            "lifecycle",
            "politicas",
            "acceso",
            "gobierno",
        ),
        "brief_discovery": (
            "argumentos",
            "insights",
            "preguntas de negocio",
            "reviews",
            "oportunidades",
            "riesgos",
            "tensiones",
            "decisiones",
            "canales",
            "costos",
            "requisitos",
            "evidencia",
        ),
        "document_recommender": (
            "documentos relacionados",
            "documentos complementarios",
            "contexto ampliado",
            "temas compartidos",
            "diferenciadores",
            "resumen",
            "dominio",
            "coleccion",
            "reviews",
            "confianza",
            "permisos",
            "recomendacion",
        ),
    }

    def build(
        self,
        *,
        prompt: str,
        mode: SearchLevel3Mode,
    ) -> SearchLevel3RetrievalPlanDto:
        """Return a mode-expanded retrieval plan for safe SL2 evidence search."""

        mode_terms = list(self._MODE_TERMS[mode])
        retrieval_prompt = (
            f"{prompt.strip()}\n\n"
            "Busca documentos de referencia para una síntesis consultiva. "
            f"Enfoque discovery: {self._mode_label(mode)}. "
            f"Prioriza evidencia relacionada con: {', '.join(mode_terms)}. "
            "Devuelve documentos citables con resumen, metadata segura y señales de gobierno/acceso."
        )
        return SearchLevel3RetrievalPlanDto(
            original_prompt=prompt,
            retrieval_prompt=retrieval_prompt,
            mode=mode,
            planner_version=self.VERSION,
            mode_terms=mode_terms,
        )

    def _mode_label(self, mode: SearchLevel3Mode) -> str:
        labels: dict[SearchLevel3Mode, str] = {
            "po_discovery": "ideación de producto",
            "architecture_technology": "arquitectura y tecnología",
            "finance_executive": "finanzas ejecutivas",
            "sales_executive": "ventas ejecutivas",
            "cybersecurity": "ciberseguridad y gobierno de acceso",
            "brief_discovery": "argumentos B.R.I.E.F. basados en evidencia",
            "document_recommender": "recomendaciones documentales",
        }
        return labels[mode]
