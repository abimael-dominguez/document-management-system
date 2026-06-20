#!/usr/bin/env python3
"""
Semiautomatic metadata enrichment for Bindex PDF inputs.

Reads the dummy source dataset, matches documents against local PDFs, sends each
matched PDF to OpenAI, and produces a reviewed JSON draft for the Property Graph.
By default this script writes a sibling JSON draft with the __new suffix.
Use --override only if you want the script to update the source JSON directly.

Usage:
    python3 tooling/extract_pdf_metadata_with_llm.py
    python3 tooling/extract_pdf_metadata_with_llm.py --override
    python3 tooling/extract_pdf_metadata_with_llm.py --model gpt-5.5

API/LLM:
    Uses the OpenAI Responses API with OPENAI_API_KEY from .env.
    For EU data-residency projects, set OPENAI_BASE_URL=https://eu.api.openai.com/v1.
    The default model is defined in this script as gpt-5.4-mini.
    You can override it per run with --model.

Write behavior:
    Default mode writes a reviewable draft next to the source file, e.g.
    data/input/source_dummy_sample__new.json.
    --override overwrites data/input/source_dummy_sample.json after creating a
    backup in tmp/metadata_enrichment/source_dummy_sample.before_override.json.

Updated fields:
    abstract, sensitivity_level, compliance_policy, domain, topics, version,
    marked_for_deletion, retention_days_remaining, title_content_match_score,
    has_pii, is_scanned.

Metadata rules:
    abstract should be 90-130 Spanish words, useful for enterprise document search.
    domain, sensitivity_level and compliance_policy are validated against
    existing catalogs; out-of-catalog suggestions are logged but not applied.
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE_PATH = ROOT_DIR / "data" / "input" / "source_dummy_sample.json"
DEFAULT_PDFS_DIR = ROOT_DIR / "data" / "input" / "pdfs"
DEFAULT_CATALOGS_DIR = ROOT_DIR / "data" / "input" / "catalogs"
DEFAULT_BACKUP_PATH = ROOT_DIR / "tmp" / "metadata_enrichment" / "source_dummy_sample.before_override.json"
DEFAULT_MODEL = "gpt-5.4-mini"

UPDATE_FIELDS = {
    "abstract",
    "sensitivity_level",
    "compliance_policy",
    "domain",
    "topics",
    "version",
    "marked_for_deletion",
    "retention_days_remaining",
    "title_content_match_score",
    "has_pii",
    "is_scanned",
}


@dataclass
class UpdateResult:
    doc_id: str
    file_name: str
    status: str
    changed_fields: dict[str, dict[str, Any]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    other_proposed_values: list[str] = field(default_factory=list)


@dataclass
class Catalogs:
    domains: dict[str, dict[str, Any]]
    sensitivities: dict[str, dict[str, Any]]
    compliance_policies: dict[str, dict[str, Any]]


def load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        return
    load_dotenv(env_path)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_catalog_by_key(path: Path, key: str) -> dict[str, dict[str, Any]]:
    payload = load_json(path)
    values = payload.get("values", [])
    catalog: dict[str, dict[str, Any]] = {}
    for value in values:
        if value.get("enabled", True) and value.get(key):
            catalog[str(value[key])] = value
    return catalog


def load_catalogs(catalogs_dir: Path = DEFAULT_CATALOGS_DIR) -> Catalogs:
    return Catalogs(
        domains=load_catalog_by_key(catalogs_dir / "catalog_domains.json", "domain_id"),
        sensitivities=load_catalog_by_key(
            catalogs_dir / "catalog_sensitivity_levels.json",
            "code",
        ),
        compliance_policies=load_catalog_by_key(
            catalogs_dir / "catalog_compliance_policies.json",
            "code",
        ),
    )


def iter_pdf_files(pdfs_dir: Path) -> list[Path]:
    if not pdfs_dir.exists():
        return []
    return sorted(pdfs_dir.glob("**/*.pdf"), key=lambda path: path.name.lower())


def match_pdfs_to_documents(source: dict[str, Any], pdfs_dir: Path) -> tuple[list[tuple[dict[str, Any], Path]], list[Path]]:
    documents_by_file = {
        doc.get("file_name"): doc
        for doc in source.get("documents", [])
        if doc.get("file_name")
    }
    matched: list[tuple[dict[str, Any], Path]] = []
    skipped: list[Path] = []
    for pdf_path in iter_pdf_files(pdfs_dir):
        doc = documents_by_file.get(pdf_path.name)
        if doc is None:
            skipped.append(pdf_path)
            continue
        matched.append((doc, pdf_path))
    return matched, skipped


def compact_catalogs_for_prompt(catalogs: Catalogs) -> dict[str, list[dict[str, str]]]:
    return {
        "domains": [
            {
                "domain_id": value["domain_id"],
                "domain_name": value["domain_name"],
                "description": value.get("description", ""),
            }
            for value in catalogs.domains.values()
        ],
        "sensitivity_levels": [
            {
                "code": value["code"],
                "name": value.get("name", ""),
                "description": value.get("description", ""),
            }
            for value in catalogs.sensitivities.values()
        ],
        "compliance_policies": [
            {
                "code": value["code"],
                "name": value.get("name", ""),
                "description": value.get("description", ""),
            }
            for value in catalogs.compliance_policies.values()
        ],
    }


def build_prompt(doc: dict[str, Any], catalogs: Catalogs) -> str:
    catalog_block = json.dumps(compact_catalogs_for_prompt(catalogs), ensure_ascii=False)
    current_metadata = {
        key: doc.get(key)
        for key in sorted(UPDATE_FIELDS)
        if key in doc
    }
    return f"""
Eres un analista senior de documentación bancaria para DemoBank.
Trabajas con Bindex, un gestor documental metadata-first usado por clientes
comerciales, usuarios enterprise y personal interno.

Analiza el archivo adjunto y devuelve únicamente JSON válido conforme al schema.
Actualiza solo los campos solicitados. No inventes campos nuevos.

Reglas importantes:
- abstract: 90-130 palabras, en español y en un solo párrafo. Debe funcionar
  como preview de búsqueda documental: ayudar a reconocer el contenido y decidir
  si conviene abrir el archivo.
- Bindex es metadata-first, pero el abstract no debe vaciar metadatos ni listar
  etiquetas. Los campos estructurados ya capturan dominio, sensibilidad,
  cumplimiento, temas, fechas y banderas operativas. Usa el abstract para
  aportar contexto, intención, utilidad, alcance práctico y diferenciadores que
  no quedan bien expresados como metadata.
- Detecta la audiencia probable y adapta el tono sin declararla como etiqueta:
  clientes generales/banca comercial, clientes enterprise o personal interno.
- Explica qué tipo de documento es, de qué tema, producto, proceso, política,
  servicio, canal, área o decisión trata, y a quién le serviría.
- Prioriza detalles concretos del archivo: requisitos, operaciones, canales,
  beneficios, costos, límites, fechas, vigencia, responsables, controles,
  riesgos, evidencias, pasos, excepciones o términos de negocio importantes.
  Adapta el énfasis al contenido real: comercial, política/proceso o técnico.
- Usa señales de énfasis del documento para distinguirlo de otros resultados
  (títulos, subtítulos, negritas, comillas, mayúsculas, nombres de producto,
  proceso o área), solo si aportan contexto. No copies listas largas ni slogans
  sin explicación.
- Si el documento pertenece a una familia de archivos parecidos, resalta el
  diferencial principal frente a otros documentos de la misma familia: segmento,
  canal de contratación, moneda, vigencia, público objetivo, límite operativo,
  ubicación, modalidad, beneficio o condición especial.
- Evita iniciar todos los abstracts con la misma fórmula; alterna aperturas de
  forma natural o empieza directo con el nombre del producto, proceso, política
  o servicio.
- No menciones GraphRAG, nodos, embeddings, metadata, PII, clasificación interna
  ni señales técnicas de cumplimiento dentro del abstract. Esos datos se
  poblarán en otros campos estructurados.
- Puedes mencionar avisos regulatorios visibles para el usuario, como IPAB,
  CONDUSEF, comisiones, GAT o privacidad, solo si ayudan a entender el contenido
  del documento.
- Usa tono claro, concreto y de catálogo documental enterprise. Evita sonar como
  auditoría interna o análisis técnico.
- domain, sensitivity_level y compliance_policy deben elegirse solo de los
  catálogos incluidos. Si detectas un valor mejor que no existe, repórtalo en
  other_proposed_values y usa el valor válido más cercano.
- title_content_match_score debe ser un número de 0 a 1.
- has_pii, is_scanned y marked_for_deletion deben ser booleanos.
- topics debe contener entre 1 y 5 temas útiles para recuperación semántica.

Documento:
{json.dumps({"doc_id": doc.get("doc_id"), "title": doc.get("title"), "file_name": doc.get("file_name"), "current_metadata": current_metadata}, ensure_ascii=False)}

Catálogos permitidos:
{catalog_block}
""".strip()


def metadata_response_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "abstract": {"type": "string"},
            "sensitivity_level": {"type": "string"},
            "compliance_policy": {"type": "string"},
            "domain": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "domain_id": {"type": "string"},
                    "domain_name": {"type": "string"},
                },
                "required": ["domain_id", "domain_name"],
            },
            "topics": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "topic_id": {"type": "string"},
                        "topic_name": {"type": "string"},
                    },
                    "required": ["topic_id", "topic_name"],
                },
            },
            "version": {"type": "string"},
            "marked_for_deletion": {"type": "boolean"},
            "retention_days_remaining": {"type": "integer"},
            "title_content_match_score": {"type": "number"},
            "has_pii": {"type": "boolean"},
            "is_scanned": {"type": "boolean"},
            "other_proposed_values": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "field": {"type": "string"},
                        "value": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                    "required": ["field", "value", "reason"],
                },
            },
            "warnings": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": [
            "abstract",
            "sensitivity_level",
            "compliance_policy",
            "domain",
            "topics",
            "version",
            "marked_for_deletion",
            "retention_days_remaining",
            "title_content_match_score",
            "has_pii",
            "is_scanned",
            "other_proposed_values",
            "warnings",
        ],
    }


def call_openai_for_pdf(
    pdf_path: Path,
    doc: dict[str, Any],
    catalogs: Catalogs,
    model: str,
) -> dict[str, Any]:
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError(
            "Falta instalar la dependencia 'openai'. Ejecuta: pip install -r requirements.txt"
        ) from exc

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Falta OPENAI_API_KEY. Crea .env a partir de .env.example.")

    base_url = os.getenv("OPENAI_BASE_URL") or None
    client = OpenAI(api_key=api_key, base_url=base_url)
    pdf_b64 = base64.b64encode(pdf_path.read_bytes()).decode("ascii")
    response = client.responses.create(
        model=model,
        input=[
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": build_prompt(doc, catalogs)},
                    {
                        "type": "input_file",
                        "filename": pdf_path.name,
                        "file_data": f"data:application/pdf;base64,{pdf_b64}",
                    },
                ],
            }
        ],
        text={
            "format": {
                "type": "json_schema",
                "name": "bindex_metadata_enrichment",
                "schema": metadata_response_schema(),
                "strict": True,
            }
        },
    )
    return parse_openai_json_response(response)


def parse_openai_json_response(response: Any) -> dict[str, Any]:
    output_text = getattr(response, "output_text", None)
    if output_text:
        return json.loads(output_text)

    if isinstance(response, dict):
        output = response.get("output", [])
    else:
        output = getattr(response, "output", [])

    for item in output:
        content = item.get("content", []) if isinstance(item, dict) else getattr(item, "content", [])
        for part in content:
            if isinstance(part, dict):
                text = part.get("text") or part.get("json")
            else:
                text = getattr(part, "text", None) or getattr(part, "json", None)
            if isinstance(text, dict):
                return text
            if text:
                return json.loads(text)
    raise ValueError("OpenAI no devolvió JSON interpretable.")


def read_candidate_id(value: Any, keys: tuple[str, ...]) -> str:
    if isinstance(value, dict):
        for key in keys:
            if value.get(key):
                return str(value[key]).strip()
        return ""
    return str(value).strip() if value is not None else ""


def add_other_value(result: UpdateResult, field_name: str, value: Any, reason: str) -> None:
    if isinstance(value, dict):
        display = value.get("code") or value.get("domain_id") or value.get("topic_id") or value.get("value") or value
    else:
        display = value
    message = f"{field_name}: {display}"
    if message not in result.other_proposed_values:
        result.other_proposed_values.append(message)
    warning = f"proposed {field_name} not in catalog: {display}. {reason}".strip()
    if warning not in result.warnings:
        result.warnings.append(warning)


def bool_as_source_string(value: Any) -> str:
    if isinstance(value, bool):
        return "True" if value else "False"
    text = str(value).strip().lower()
    return "True" if text in {"true", "1", "yes", "si", "sí"} else "False"


def format_score(value: Any) -> str:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return ""
    score = max(0.0, min(1.0, score))
    return f"{score:.2f}".rstrip("0").rstrip(".")


def slug_topic_id(topic_name: str) -> str:
    normalized = (
        topic_name.upper()
        .replace("Á", "A")
        .replace("É", "E")
        .replace("Í", "I")
        .replace("Ó", "O")
        .replace("Ú", "U")
        .replace("Ü", "U")
        .replace("Ñ", "N")
    )
    slug = re.sub(r"[^A-Z0-9]+", "_", normalized).strip("_")
    return f"TOP_{slug[:48] or 'TBD'}"


def normalize_topics(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    topics: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in value:
        if isinstance(item, dict):
            topic_name = str(item.get("topic_name") or item.get("name") or item.get("topic_id") or "").strip()
            topic_id = str(item.get("topic_id") or "").strip()
        else:
            topic_name = str(item).strip()
            topic_id = ""
        if not topic_name:
            continue
        topic_id = topic_id or slug_topic_id(topic_name)
        if topic_id in seen:
            continue
        seen.add(topic_id)
        topics.append({"topic_id": topic_id, "topic_name": topic_name})
        if len(topics) == 5:
            break
    return topics


def candidate_other_values(proposed: dict[str, Any]) -> list[dict[str, str]]:
    values = proposed.get("other_proposed_values")
    if not isinstance(values, list):
        return []
    normalized: list[dict[str, str]] = []
    for item in values:
        if isinstance(item, dict):
            normalized.append(
                {
                    "field": str(item.get("field", "")).strip(),
                    "value": str(item.get("value", "")).strip(),
                    "reason": str(item.get("reason", "")).strip(),
                }
            )
    return normalized


def sanitize_metadata_update(
    doc: dict[str, Any],
    proposed: dict[str, Any],
    catalogs: Catalogs,
) -> tuple[dict[str, Any], UpdateResult]:
    updated = copy.deepcopy(doc)
    result = UpdateResult(
        doc_id=str(doc.get("doc_id", "")),
        file_name=str(doc.get("file_name", "")),
        status="unchanged",
    )

    def set_if_changed(field_name: str, value: Any) -> None:
        before = updated.get(field_name)
        if before == value:
            return
        updated[field_name] = value
        result.changed_fields[field_name] = {"before": before, "after": value}

    if "abstract" in proposed and isinstance(proposed["abstract"], str) and proposed["abstract"].strip():
        set_if_changed("abstract", proposed["abstract"].strip())

    if "sensitivity_level" in proposed:
        candidate = read_candidate_id(proposed["sensitivity_level"], ("code", "sensitivity_level", "name"))
        if candidate in catalogs.sensitivities:
            set_if_changed("sensitivity_level", candidate)
        elif candidate:
            add_other_value(result, "sensitivity_level", candidate, "Se conserva el valor actual.")

    if "compliance_policy" in proposed:
        candidate = read_candidate_id(proposed["compliance_policy"], ("code", "compliance_policy", "name"))
        if candidate in catalogs.compliance_policies:
            set_if_changed("compliance_policy", candidate)
        elif candidate:
            add_other_value(result, "compliance_policy", candidate, "Se conserva el valor actual.")

    if "domain" in proposed:
        candidate = read_candidate_id(proposed["domain"], ("domain_id", "code", "id", "domain_name"))
        if candidate in catalogs.domains:
            catalog_domain = catalogs.domains[candidate]
            set_if_changed(
                "domain",
                {
                    "domain_id": catalog_domain["domain_id"],
                    "domain_name": catalog_domain["domain_name"],
                },
            )
        elif candidate:
            add_other_value(result, "domain", candidate, "Se conserva el dominio actual.")

    if "topics" in proposed:
        topics = normalize_topics(proposed["topics"])
        if topics:
            set_if_changed("topics", topics)

    if "version" in proposed:
        version = str(proposed["version"]).strip()
        if version:
            set_if_changed("version", version)

    if "marked_for_deletion" in proposed:
        set_if_changed("marked_for_deletion", bool_as_source_string(proposed["marked_for_deletion"]))

    if "retention_days_remaining" in proposed:
        retention = proposed["retention_days_remaining"]
        if retention is not None and str(retention).strip():
            set_if_changed("retention_days_remaining", str(retention).strip())

    if "title_content_match_score" in proposed:
        score = format_score(proposed["title_content_match_score"])
        if score:
            set_if_changed("title_content_match_score", score)

    if "has_pii" in proposed:
        set_if_changed("has_pii", bool_as_source_string(proposed["has_pii"]))

    if "is_scanned" in proposed:
        set_if_changed("is_scanned", bool_as_source_string(proposed["is_scanned"]))

    for item in candidate_other_values(proposed):
        if item["field"] and item["value"]:
            add_other_value(result, item["field"], item["value"], item.get("reason", "Reportado por el modelo."))

    for warning in proposed.get("warnings", []) if isinstance(proposed.get("warnings"), list) else []:
        warning_text = str(warning).strip()
        if warning_text and warning_text not in result.warnings:
            result.warnings.append(warning_text)

    result.status = "updated" if result.changed_fields else "unchanged"
    return updated, result


def enrich_source(
    source: dict[str, Any],
    pdfs_dir: Path,
    catalogs: Catalogs,
    model: str,
    limit: int | None = None,
    enricher: Any = call_openai_for_pdf,
) -> tuple[dict[str, Any], list[UpdateResult], list[Path]]:
    enriched_source = copy.deepcopy(source)
    matched, skipped = match_pdfs_to_documents(enriched_source, pdfs_dir)
    if limit is not None:
        matched = matched[:limit]

    results: list[UpdateResult] = []
    for doc, pdf_path in matched:
        print(f"[{doc.get('doc_id')}] {pdf_path.name}")
        try:
            proposed = enricher(pdf_path, doc, catalogs, model)
            updated_doc, result = sanitize_metadata_update(doc, proposed, catalogs)
            doc.clear()
            doc.update(updated_doc)
        except Exception as exc:  # noqa: BLE001 - CLI should continue with the next document.
            result = UpdateResult(
                doc_id=str(doc.get("doc_id", "")),
                file_name=pdf_path.name,
                status="error",
                warnings=[str(exc)],
            )
        log_document_result(result)
        results.append(result)

    return enriched_source, results, skipped


def log_document_result(result: UpdateResult) -> None:
    print(f"  status: {result.status}")
    if result.changed_fields:
        print("  fields:")
        for field_name, change in result.changed_fields.items():
            print(f"    {field_name}:")
            print(f"      before: {format_log_value(change['before'])}")
            print(f"      after:  {format_log_value(change['after'])}")
    if result.other_proposed_values:
        print(f"  other proposed values: {', '.join(result.other_proposed_values)}")
    if result.warnings:
        print("  warnings:")
        for warning in result.warnings:
            print(f"    - {warning}")
    print()


def format_log_value(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def default_draft_path_for_source(source_path: Path) -> Path:
    return source_path.with_name(f"{source_path.stem}__new{source_path.suffix}")


def write_draft(enriched_source: dict[str, Any], draft_path: Path) -> None:
    write_json(draft_path, enriched_source)


def override_source_with_backup(
    source_path: Path,
    enriched_source: dict[str, Any],
    backup_path: Path = DEFAULT_BACKUP_PATH,
) -> None:
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_path, backup_path)
    write_json(source_path, enriched_source)


def print_summary(
    processed_count: int,
    results: list[UpdateResult],
    skipped_count: int,
    warning_count: int,
    output_path: Path,
    overridden: bool,
) -> None:
    updated_count = sum(1 for result in results if result.status == "updated")
    print(f"Processed: {processed_count} PDFs")
    print(f"Updated: {updated_count} documents")
    print(f"Skipped: {skipped_count}")
    print(f"Warnings: {warning_count}")
    label = "Overridden" if overridden else "Draft"
    print(f"{label}: {output_path.relative_to(ROOT_DIR) if output_path.is_absolute() else output_path}")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Lee PDFs, extrae metadata inferida con OpenAI y genera un draft revisable.",
    )
    parser.add_argument("--override", action="store_true", help="Sobrescribe el JSON fuente y genera backup.")
    parser.add_argument("--limit", type=int, default=None, help="Procesa solo los primeros N PDFs coincidentes.")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE_PATH)
    parser.add_argument("--pdfs-dir", type=Path, default=DEFAULT_PDFS_DIR)
    parser.add_argument("--catalogs-dir", type=Path, default=DEFAULT_CATALOGS_DIR)
    parser.add_argument(
        "--draft",
        type=Path,
        default=None,
        help="Draft output path. Default: sibling source file with __new suffix.",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"OpenAI model to use. Default: {DEFAULT_MODEL}.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    load_env_file(ROOT_DIR / ".env")

    if not os.getenv("OPENAI_API_KEY") and args.limit != 0:
        print("Error: falta OPENAI_API_KEY. Crea .env a partir de .env.example.", file=sys.stderr)
        return 2

    source = load_json(args.source)
    catalogs = load_catalogs(args.catalogs_dir)

    enriched_source, results, skipped = enrich_source(
        source=source,
        pdfs_dir=args.pdfs_dir,
        catalogs=catalogs,
        model=args.model,
        limit=args.limit,
    )

    if args.override:
        override_source_with_backup(args.source, enriched_source)
        output_path = args.source
    else:
        output_path = args.draft or default_draft_path_for_source(args.source)
        write_draft(enriched_source, output_path)

    warning_count = sum(len(result.warnings) for result in results)
    print_summary(
        processed_count=len(results),
        results=results,
        skipped_count=len(skipped),
        warning_count=warning_count,
        output_path=output_path,
        overridden=args.override,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
