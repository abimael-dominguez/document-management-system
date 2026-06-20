"""Build provider prompts from safe SL3 evidence and templates."""

from __future__ import annotations

import json

from src.application.dtos.search_level2_evidence_dto import (
    SearchLevel2EvidenceDocumentDto,
    SearchLevel2EvidencePacketDto,
)
from src.application.dtos.search_level3_dto import (
    SearchLevel3ReviewInsightDto,
    SearchLevel3SynthesisPromptDto,
    SearchLevel3TemplateDto,
)


class SearchLevel3PromptBuilder:
    """Serialize only allowlisted evidence into a synthesis prompt."""

    def build(
        self,
        *,
        prompt: str,
        template: SearchLevel3TemplateDto,
        evidence: SearchLevel2EvidencePacketDto,
        review_insights: list[SearchLevel3ReviewInsightDto],
        model: str | None,
        lens_context: dict | None = None,
    ) -> SearchLevel3SynthesisPromptDto:
        """Return the final provider prompt without vectors or protected source text."""

        language_rules = self._language_rules_for_template(template=template)
        lens_context = lens_context or {}
        lens_annotations = self._lens_annotations_by_doc_id(lens_context)
        payload = {
            "user_prompt": prompt,
            "required_sections": template.section_instructions,
            "lens_context": lens_context,
            "visible_documents": [
                self._visible_document_payload(document, lens_annotations)
                for document in evidence.visible_documents
            ],
            "redacted_documents": [
                self._metadata_only_document_payload(document, lens_annotations)
                for document in evidence.redacted_documents
            ],
            "review_insights": [
                insight.model_dump()
                for insight in review_insights
            ],
            "citation_rules": {
                "format": "[DOC_ID]",
                "allowed_citation_ids": [citation.citation_id for citation in evidence.citations],
            },
            "language_rules": language_rules,
        }
        user_prompt = self._user_prompt_for_template(template=template, payload=payload)
        return SearchLevel3SynthesisPromptDto(
            system_prompt=template.system_prompt,
            user_prompt=user_prompt,
            template_version=template.version,
            mode=template.mode,
            model=model,
        )

    def _user_prompt_for_template(
        self,
        *,
        template: SearchLevel3TemplateDto,
        payload: dict,
    ) -> str:
        if template.mode == "brief_discovery":
            return (
                "Genera 5 argumentos B.R.I.E.F. separados usando este paquete de "
                "evidencia seguro. Cada argumento debe responder una pregunta de negocio "
                "o interés, defender una postura y citar cada afirmación documental. "
                "Distingue contenido autorizado de metadata permitida.\n\n"
                f"{json.dumps(payload, ensure_ascii=False, sort_keys=True)}"
            )
        if template.mode == "document_recommender":
            return (
                "Genera recomendaciones documentales usando este paquete de evidencia "
                "seguro y el lens_context. Recomienda máximo 3 documentos visibles de "
                "visible_documents; no uses redacted_documents como recomendaciones "
                "principales. Explica por qué encajan, qué aportan nuevo, cuándo "
                "usarlos, el nivel de confianza y cita cada afirmación documental. "
                "Distingue contenido autorizado de metadata permitida por permisos.\n\n"
                f"{json.dumps(payload, ensure_ascii=False, sort_keys=True)}"
            )
        return (
            "Redacta un memo consultivo usando este paquete de evidencia seguro. "
            "Mantén los encabezados solicitados, cita cada afirmación documental y "
            "distingue contenido autorizado de metadata permitida por permisos.\n\n"
            f"{json.dumps(payload, ensure_ascii=False, sort_keys=True)}"
        )

    def _language_rules_for_template(self, *, template: SearchLevel3TemplateDto) -> dict[str, str]:
        if template.mode == "brief_discovery":
            return self._brief_recommendation_language_rules()
        if template.mode == "document_recommender":
            return self._document_recommender_language_rules()
        return self._consultative_language_rules()

    def _consultative_language_rules(self) -> dict[str, str]:
        return {
            "executive_conclusion": (
                "Empieza con una conclusión ejecutiva de 2 a 4 frases. Debe decir "
                "qué harías, con qué evidencia fuerte, qué queda limitado por "
                "permisos y qué acceso conviene solicitar antes de decidir."
            ),
            "evidence_strength": (
                "Incluye un mapa breve de evidencia: fuerte/autorizada, limitada "
                "por permisos, histórica/no operativa si aplica. No trates metadata "
                "permitida como si fuera contenido leído."
            ),
            "visible_documents": (
                "Puedes sintetizar safe_summary y safe_metadata. Cita como evidencia "
                "documental autorizada."
            ),
            "redacted_documents": (
                "Solo puedes usar safe_metadata. Escribe 'según metadata permitida' "
                "y 'contenido no disponible por permisos'. No digas que leíste ni "
                "resumaste el contenido. Cuando un documento bloqueado pueda cambiar "
                "la decisión, recomienda solicitar acceso al documento por su "
                "citation_id."
            ),
            "digital_claims": (
                "Evita sobreafirmar digitalización. Si un documento solo menciona "
                "servicios digitales o canales, escribe 'componentes digitales' o "
                "'producto con señales digitales', no 'digital end-to-end'."
            ),
            "confidence": (
                "Incluye 'Nivel de confianza' con Alto, Medio o Bajo y una razón breve."
            ),
            "governance": (
                "Agrupa sensibilidad, cumplimiento, fuente, cifrado y ciclo de vida "
                "en 'Gobierno y acceso' cuando sean relevantes."
            ),
            "artifact_blocks": (
                "Puedes usar bloques fenced Markdown únicamente si hacen el memo "
                "más accionable: ```text para prompt/checklist, ```json para "
                "estructura de datos o ```mermaid para flujos/arquitectura. "
                "No incluyas código si no aporta claridad a la decisión. No uses "
                "Mermaid ni componentes técnicos si la evidencia no menciona APIs, "
                "servicios, integraciones o componentes equivalentes."
            ),
        }

    def _brief_recommendation_language_rules(self) -> dict[str, str]:
        return {
            "format": (
                "Entrega exactamente 5 B.R.I.E.F.s separados. Usa etiquetas bilingües: "
                "Headline (titular), Question (pregunta), Background (contexto), "
                "Relevance (relevancia), Information (información), Ending (cierre) "
                "y Follow-up (siguiente paso). No agregues Nivel de confianza ni "
                "resumen ejecutivo."
            ),
            "argument_focus": (
                "Cada B.R.I.E.F. debe responder una pregunta distinta y defender una "
                "postura. Busca oportunidad, riesgo, tensión, señal de usuario, costo, "
                "canal, requisito, vigencia, cumplimiento o hueco de acceso."
            ),
            "headline": (
                "Cada B.R.I.E.F. empieza con un encabezado Markdown ### en negritas. "
                "El titular debe decir la conclusión, no el tema."
            ),
            "question": (
                "Question (pregunta) plantea una pregunta de negocio o interés que "
                "surge de la evidencia, no del vocabulario de metadata."
            ),
            "information": (
                "Information (información) contiene el insight central. Si comparas "
                "fuentes, usa bullets de máximo 20 palabras."
            ),
            "language": "Escribe explicaciones en español neutro para México y España.",
            "voice": (
                "Usa voz activa, frases cortas, verbos fuertes y lenguaje simple. "
                "Evita frases pasivas, adverbios decorativos, jerga y verbos ocultos."
            ),
            "visible_documents": (
                "Puedes sintetizar safe_summary, safe_metadata y review_insights con "
                "citas [DOC_ID]. Prioriza abstracts y reviews sobre etiquetas."
            ),
            "redacted_documents": (
                "Usa solo safe_metadata. Escribe 'según metadata permitida' y "
                "'contenido no disponible por permisos'. Menciónalos solo en Follow-up "
                "(siguiente paso) como acceso por solicitar."
            ),
            "grounding": (
                "Extrae conclusiones de hechos observables: resumen, reviews, título, "
                "dominio, temas, canales, costos, requisitos, cumplimiento o fuente. "
                "No agregues inferencias que no salgan del paquete."
            ),
            "no_metadata_dump": (
                "No copies metadata como inventario. Dominio, topics, source, tags y "
                "scores solo sirven si sostienen una pregunta o una postura."
            ),
            "thin_evidence": (
                "Si la evidencia no alcanza para cinco ideas fuertes, dedica un "
                "B.R.I.E.F. a explicar qué dato o acceso falta y qué decisión bloquea."
            ),
            "no_extra_sections": "No incluyas secciones fuera del formato B.R.I.E.F. indicado.",
        }

    def _document_recommender_language_rules(self) -> dict[str, str]:
        return {
            "tone": (
                "Escribe como copiloto documental: claro, útil, cercano y preciso. "
                "Evita tono literario, metáforas largas o escenas inventadas."
            ),
            "shape": (
                "Recomienda máximo 3 documentos en bloques breves. Evita fichas "
                "frías, inventarios de metadata e introducciones largas."
            ),
            "required_details": (
                "Para cada documento incluye título en negritas, razón de encaje, "
                "aporte diferencial, cuándo usarlo y nivel de confianza. Cada detalle "
                "factual debe venir de safe_summary o safe_metadata. lens_context solo "
                "explica el criterio de priorización, no sustenta afirmaciones factuales."
            ),
            "visible_documents": (
                "Puedes usar safe_summary, safe_metadata y lens annotations. Cita cada "
                "documento con [DOC_ID]."
            ),
            "redacted_documents": (
                "No recomiendes documentos restringidos como una de las 3 opciones "
                "principales. Si importan, menciónalos solo al final como acceso por "
                "solicitar, usando safe_metadata, 'según metadata permitida' y sin "
                "resumir contenido restringido."
            ),
            "no_graph_jargon": "No menciones grafos, nodos, embeddings, bases de datos ni recuperación.",
            "enterprise_documents": (
                "Si las fuentes son documentos empresariales, recomiéndalas como lecturas "
                "documentales, no como novelas."
            ),
            "no_results": (
                "Si no hay evidencia visible, conserva el tono útil y sugiere dos "
                "rutas de búsqueda documental alternativas."
            ),
        }

    def _visible_document_payload(
        self,
        document: SearchLevel2EvidenceDocumentDto,
        lens_annotations: dict[str, dict],
    ) -> dict:
        payload = document.model_dump()
        payload.update(self._lens_annotation_for_document(document, lens_annotations))
        payload["evidence_scope"] = "content_and_metadata"
        payload["allowed_language"] = (
            "Contenido autorizado para síntesis: puedes usar safe_summary, safe_metadata "
            "y review_insights asociados."
        )
        return payload

    def _metadata_only_document_payload(
        self,
        document: SearchLevel2EvidenceDocumentDto,
        lens_annotations: dict[str, dict],
    ) -> dict:
        payload = {
            "citation_id": document.citation_id,
            "doc_id": document.doc_id,
            "title": document.title,
            "evidence_scope": "metadata_only_permission_limited",
            "allowed_language": (
                "Contenido no disponible por permisos. Usar solo safe_metadata y "
                "describirlo como candidato según metadata permitida."
            ),
            "safe_metadata": document.safe_metadata,
            "retrieval_sources": document.retrieval_sources,
        }
        payload.update(self._lens_annotation_for_document(document, lens_annotations))
        return payload

    def _lens_annotations_by_doc_id(self, lens_context: dict) -> dict[str, dict]:
        annotations = lens_context.get("document_annotations", [])
        if not isinstance(annotations, list):
            return {}
        return {
            annotation["doc_id"]: annotation
            for annotation in annotations
            if isinstance(annotation, dict) and isinstance(annotation.get("doc_id"), str)
        }

    def _lens_annotation_for_document(
        self,
        document: SearchLevel2EvidenceDocumentDto,
        lens_annotations: dict[str, dict],
    ) -> dict:
        annotation = lens_annotations.get(document.doc_id, {})
        return {
            key: annotation[key]
            for key in ("lens_priority", "lens_reason", "lens_signals")
            if key in annotation
        }
