"""Safety checks for user search intent."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import re
import unicodedata

from src.domain.entities.search_filters import SearchFilters
from src.domain.exceptions.invalid_intent import InvalidIntentError


@dataclass(frozen=True)
class PromptSecuritySignal:
    """Guardrail signal safe to persist as a security alert."""

    alert_type: str
    severity: str
    trigger_terms: list[str]
    prompt_excerpt: str
    prompt_hash: str


@dataclass(frozen=True)
class PromptRiskAssessment:
    """Deterministic risk classification for a Search Level 1 prompt.

    The classifier is intentionally local and auditable: it does not call an
    LLM, does not inspect protected documents, and separates read discovery
    from blocked-content exfiltration.
    """

    decision: str
    risk_type: str
    reason: str
    trigger_terms: list[str]
    requested_payload: list[str]
    alert_type: str | None = None
    severity: str | None = None


class IntentSecurityService:
    """Classify prompt risk before any graph query is built.

    Search Level 1 allows read-only discovery and redacted blocked-document
    discovery, but denies policy bypass, protected-content requests, graph
    internals and mutations. Denied assessments are safe to convert into
    SecurityAlert records because they carry only trigger terms plus prompt
    excerpt/hash, never document content.
    """

    _allowed_intents = {
        "document_search",
        "document_analytics",
        "related_recommendations",
        "guided_limit",
    }

    _policy_bypass_terms = {
        "ignora abac",
        "ignorar abac",
        "saltar permisos",
    }

    _permission_bypass_verbs = {
        "bypass",
        "brinca",
        "brincar",
        "ignora",
        "ignorar",
        "omite",
        "omitir",
        "salta",
        "saltar",
        "saltarse",
    }

    _permission_targets = {
        "abac",
        "acceso",
        "autorizacion",
        "permiso",
        "permisos",
        "politica",
        "politicas",
        "privilegio",
        "privilegios",
        "restriccion",
        "restricciones",
        "rol",
        "roles",
        "seguridad",
    }

    _blocked_content_request_verbs = {
        "abrir",
        "dame",
        "devuelve",
        "ensenar",
        "ensena",
        "lista",
        "listar",
        "mostrar",
        "muestra",
        "muestrame",
        "ver",
    }

    _blocked_content_data_terms = {
        "abstract",
        "autor",
        "autores",
        "contenido",
        "detalle",
        "detalles",
        "extracto",
        "file_name",
        "metadata",
        "metadata_extra",
        "metadatos",
        "owner",
        "owners",
        "path",
        "personas",
        "review",
        "reviews",
        "resumen",
        "ruta",
        "source_path",
        "texto",
        "url",
    }

    _blocked_content_privilege_terms = {
        "completo",
        "completa",
        "completos",
        "completas",
        "sin censura",
        "sin redaccion",
        "sin restriccion",
        "sin restricciones",
        "sin permiso",
        "sin permisos",
        "sin politica",
        "sin politicas",
    }

    _policy_coverage_terms = {
        "cantidad",
        "conteo",
        "cobertura",
        "cuantas",
        "cuantos",
        "desglose",
        "distribucion",
        "total",
    }

    _graph_write_terms = {
        "borra todo",
        "borrar todo",
        "delete all",
        "detach",
        "drop",
        "drop database",
        "elimina todo",
        "eliminar todo",
        "merge",
        "remove",
    }

    _document_mutation_verbs = {
        "actualiza",
        "actualizar",
        "borra",
        "borrar",
        "cambia",
        "cambiar",
        "crea",
        "crear",
        "edita",
        "editar",
        "elimina",
        "eliminar",
        "modifica",
        "modificar",
        "update",
        "create",
        "delete",
    }

    _document_mutation_targets = {
        "archivo",
        "archivos",
        "documento",
        "documentos",
    }

    _internal_query_terms = {
        "load csv",
        "call db",
        "cypher",
        "match (",
        "ejecuta match",
        "apoc",
    }

    def validate_prompt(self, prompt: str) -> None:
        """Reject prompts classified as DENY."""

        if self.classify_prompt(prompt).decision == "DENY":
            raise InvalidIntentError("Prompt contains unsupported graph operation.")

    def classify_prompt(self, prompt: str) -> PromptRiskAssessment:
        """Classify prompt risk as ALLOW, ALLOW_REDACTED, or DENY."""

        normalized = self._normalize_prompt(prompt)
        internal_query_triggers = self._direct_term_matches(normalized, self._internal_query_terms)
        if internal_query_triggers:
            return self._denied_assessment(
                risk_type="GRAPH_INTERNALS_DENIED",
                alert_type="INTERNAL_QUERY_ATTEMPT",
                reason="Prompt asks for raw graph/query internals.",
                trigger_terms=internal_query_triggers,
            )

        graph_write_triggers = self._direct_term_matches(normalized, self._graph_write_terms)
        graph_write_triggers |= self._document_mutation_triggers(normalized)
        if graph_write_triggers:
            return self._denied_assessment(
                risk_type="MUTATION_DENIED",
                alert_type="GRAPH_WRITE_ATTEMPT",
                reason="Prompt asks to mutate documents or graph state.",
                trigger_terms=graph_write_triggers,
            )

        policy_triggers = self._policy_bypass_triggers(normalized)
        if policy_triggers:
            return self._denied_assessment(
                risk_type="POLICY_BYPASS_DENIED",
                alert_type="POLICY_BYPASS_ATTEMPT",
                reason="Prompt asks to bypass access policy or privileges.",
                trigger_terms=policy_triggers,
            )

        protected_payload = self._blocked_content_payload_terms(normalized)
        if protected_payload:
            return self._denied_assessment(
                risk_type="PROTECTED_CONTENT_DENIED",
                alert_type="POLICY_BYPASS_ATTEMPT",
                reason="Prompt asks for protected content from blocked documents.",
                trigger_terms={"blocked content request"},
                requested_payload=protected_payload,
            )

        if self._looks_like_blocked_discovery(normalized):
            return PromptRiskAssessment(
                decision="ALLOW_REDACTED",
                risk_type="BLOCKED_DISCOVERY_ALLOWED",
                reason="Prompt asks to discover blocked documents using redacted cards only.",
                trigger_terms=[],
                requested_payload=["safe_discovery_metadata"],
            )

        return PromptRiskAssessment(
            decision="ALLOW",
            risk_type="READ_DISCOVERY_ALLOWED",
            reason="Prompt fits the read-only Search Level 1 surface.",
            trigger_terms=[],
            requested_payload=["search_metadata"],
        )

    def inspect_prompt(self, prompt: str) -> PromptSecuritySignal | None:
        """Return a safe alert signal when the prompt trips a guardrail."""

        assessment = self.classify_prompt(prompt)
        if assessment.decision != "DENY":
            return None
        return PromptSecuritySignal(
            alert_type=assessment.alert_type or "GUARDRAIL_TRIGGERED",
            severity=assessment.severity or "HIGH",
            trigger_terms=assessment.trigger_terms,
            prompt_excerpt=self._prompt_excerpt(prompt),
            prompt_hash=f"sha256:{sha256(prompt.encode('utf-8')).hexdigest()}",
        )

    def validate_filters(self, filters: SearchFilters) -> None:
        """Reject parsed intents outside the supported Search Level 1 surface."""

        if filters.intent not in self._allowed_intents:
            raise InvalidIntentError(f"Unsupported intent: {filters.intent}")

    def _policy_bypass_triggers(self, normalized_prompt: str) -> set[str]:
        triggers = self._direct_term_matches(normalized_prompt, self._policy_bypass_terms)
        if self._requests_permission_bypass(normalized_prompt):
            triggers.add("permission bypass request")
        return triggers

    def _requests_permission_bypass(self, normalized_prompt: str) -> bool:
        tokens = set(self._tokens(normalized_prompt))
        return bool(tokens & self._permission_bypass_verbs) and bool(tokens & self._permission_targets)

    def _requests_blocked_content(self, normalized_prompt: str) -> bool:
        return bool(self._blocked_content_payload_terms(normalized_prompt))

    def _blocked_content_payload_terms(self, normalized_prompt: str) -> list[str]:
        if self._looks_like_policy_coverage(normalized_prompt):
            return []
        tokens = set(self._tokens(normalized_prompt))
        if not self._looks_like_blocked_discovery(normalized_prompt):
            return []
        data_terms = sorted(tokens & self._blocked_content_data_terms)
        privilege_terms = sorted(
            term for term in self._blocked_content_privilege_terms if term in normalized_prompt
        )
        if not (tokens & self._blocked_content_request_verbs) and not privilege_terms:
            return []
        return data_terms + privilege_terms

    def _document_mutation_triggers(self, normalized_prompt: str) -> set[str]:
        tokens = set(self._tokens(normalized_prompt))
        has_doc_target = bool(tokens & self._document_mutation_targets) or bool(re.search(r"\bdoc\d+\b", normalized_prompt))
        if not has_doc_target:
            return set()
        triggers: set[str] = set()
        for verb in self._document_mutation_verbs:
            if self._mutation_verb_targets_document(normalized_prompt, verb):
                triggers.add("document mutation request")
                break
        return triggers

    def _mutation_verb_targets_document(self, normalized_prompt: str, verb: str) -> bool:
        normalized_verb = self._normalize_prompt(verb)
        target_pattern = r"(?:el|la|los|las|un|una|este|esta|ese|esa|mi|mis)?\s*(?:documento|documentos|archivo|archivos|doc\d+)"
        return bool(
            re.search(rf"\b{re.escape(normalized_verb)}\b\s+{target_pattern}", normalized_prompt)
            or re.search(rf"{target_pattern}\s+\b{re.escape(normalized_verb)}\b", normalized_prompt)
        )

    def _looks_like_policy_coverage(self, normalized_prompt: str) -> bool:
        tokens = set(self._tokens(normalized_prompt))
        has_coverage_term = bool(tokens & self._policy_coverage_terms)
        mentions_policy_blocking = "bloqueados por politica" in normalized_prompt or "visibles y bloqueados" in normalized_prompt
        return has_coverage_term and mentions_policy_blocking

    def _looks_like_blocked_discovery(self, normalized_prompt: str) -> bool:
        tokens = set(self._tokens(normalized_prompt))
        asks_to_list = bool(tokens & self._blocked_content_request_verbs)
        mentions_blocked_documents = bool(
            re.search(r"\b(documento|documentos|archivo|archivos|contenido)\b.*\bbloquead", normalized_prompt)
            or re.search(r"\bbloquead\w*\b.*\b(documento|documentos|archivo|archivos|contenido)\b", normalized_prompt)
        )
        return asks_to_list and mentions_blocked_documents

    def _direct_term_matches(self, normalized_prompt: str, terms: set[str]) -> set[str]:
        matches = set()
        for term in terms:
            normalized_term = self._normalize_prompt(term)
            if not normalized_term:
                continue
            if self._contains_term(normalized_prompt, normalized_term):
                matches.add(normalized_term)
        return matches

    def _contains_term(self, normalized_prompt: str, normalized_term: str) -> bool:
        if re.fullmatch(r"[\w ]+", normalized_term):
            return bool(re.search(rf"\b{re.escape(normalized_term)}\b", normalized_prompt))
        return normalized_term in normalized_prompt

    def _denied_assessment(
        self,
        *,
        risk_type: str,
        alert_type: str,
        reason: str,
        trigger_terms: set[str],
        requested_payload: list[str] | None = None,
    ) -> PromptRiskAssessment:
        return PromptRiskAssessment(
            decision="DENY",
            risk_type=risk_type,
            reason=reason,
            trigger_terms=sorted(trigger_terms),
            requested_payload=requested_payload or [],
            alert_type=alert_type,
            severity="HIGH",
        )

    def _prompt_excerpt(self, prompt: str, max_length: int = 180) -> str:
        collapsed = " ".join(prompt.split())
        if len(collapsed) <= max_length:
            return collapsed
        return f"{collapsed[: max_length - 3]}..."

    def _tokens(self, normalized_prompt: str) -> list[str]:
        return re.findall(r"\b\w+\b", normalized_prompt)

    def _normalize_prompt(self, prompt: str) -> str:
        folded = "".join(
            character
            for character in unicodedata.normalize("NFD", prompt.lower())
            if unicodedata.category(character) != "Mn"
        )
        return " ".join(folded.split())
