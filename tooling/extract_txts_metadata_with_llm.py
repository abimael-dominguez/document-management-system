#!/usr/bin/env python3
"""Generate a Bindex dummy v2 source JSON from TXT inputs.

The script reads `data/input/txts`, keeps the current
`source_dummy_sample.json` payload intact, appends one document per TXT, and
writes `data/input/source_dummy_sample_v2.json`.

LLM usage is optional. The deterministic extractor is the default path used by
tests and local generation; `--llm-mode auto|required` can ask OpenAI to refine
abstracts and topics, then validates the result against the existing catalogs.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data_pipeline.application.services.source_validator import validate_source_payload


DEFAULT_SOURCE_PATH = ROOT_DIR / "data" / "input" / "source_dummy_sample.json"
DEFAULT_TXTS_DIR = ROOT_DIR / "data" / "input" / "txts"
DEFAULT_CATALOGS_DIR = ROOT_DIR / "data" / "input" / "catalogs"
DEFAULT_OUTPUT_PATH = ROOT_DIR / "data" / "input" / "source_dummy_sample_v2.json"
DEFAULT_MODEL = "gpt-5.4-mini"
DEMO_GENERATED_AT = "2026-05-19T00:00:00+00:00"
DEMO_REVIEWED_AT = "2026-05-18T09:30:00+00:00"

DEMO_COLLECTIONS = [
    ("COLL_BLUE", "Collection: Blue"),
    ("COLL_ADVISE", "Collection: Advise"),
    ("COLL_AML", "Collection: AML"),
    ("COLL_KYC", "Collection: KYC"),
    ("COLL_RISK", "Collection: Risk"),
    ("COLL_BLUE_ENTERPRISE", "Collection: Blue Enterprise"),
    ("COLL_BLUE_SERVICING", "Collection: Blue Servicing"),
    ("COLL_NGA", "Collection: NGA"),
    ("COLL_AIFACTORY", "Collection: AIFactory"),
    ("COLL_RM", "Collection: RM"),
]


DEMO_PERSON_DIRECTORY = {
    "P007": {
        "name": "Elena Analista",
        "email": "elena.analista@example.com",
        "role": "Information Security Analyst",
        "organization_area": "ENGINEERING",
        "organization_unit": "CORPORATE SECURITY",
        "organization_subunit": "INFORMATION SECURITY",
    },
    "P_RESPONSABLE_TBD": {
        "name": "Responsable TBD",
        "email": "tbd@example.com",
        "role": "Data Architecture Responsible",
        "organization_area": "ENGINEERING",
        "organization_unit": "ARCHITECTURE",
        "organization_subunit": "DATA ARCHITECTURE",
    },
    "P_AUTO_OWNER": {
        "name": "Mariana Financiamiento",
        "email": "mariana.financiamiento@example.com",
        "role": "Auto Finance Documentation Owner",
        "organization_area": "COMMERCIAL CLIENT SOLUTIONS",
        "organization_unit": "",
        "organization_subunit": "",
    },
    "P_TDC_OWNER": {
        "name": "Javier Tarjetas",
        "email": "javier.tarjetas@example.com",
        "role": "Credit Cards Documentation Owner",
        "organization_area": "COMMERCIAL CLIENT SOLUTIONS",
        "organization_unit": "",
        "organization_subunit": "",
    },
    "P_COMPLIANCE_ANALYST": {
        "name": "Sofia Cumplimiento",
        "email": "sofia.cumplimiento@example.com",
        "role": "Compliance Analyst",
        "organization_area": "ENGINEERING",
        "organization_unit": "CORPORATE SECURITY",
        "organization_subunit": "INFORMATION SECURITY",
    },
}


PERSON_REFS = {person_id: {"person_id": person_id} for person_id in DEMO_PERSON_DIRECTORY}


FOLDER_DOMAIN_MAP = {
    "credito automotriz": "DOM_CREDITO_AUTO",
    "tarjetas de credito": "DOM_TARJETAS_TDC",
}


TOPICS = {
    "TOP_CREDITO_AUTOMOTRIZ": "Crédito automotriz",
    "TOP_ENGANCHE": "Enganche",
    "TOP_SEGURO_AUTO": "Seguro de auto",
    "TOP_PLAZOS": "Plazos",
    "TOP_REQUISITOS": "Requisitos",
    "TOP_MOTOS": "Motos",
    "TOP_FINANCIAMIENTO_MARCA": "Financiamiento de marca",
    "TOP_TARJETA_CREDITO": "Tarjeta de crédito",
    "TOP_RECOMPENSAS": "Recompensas",
    "TOP_PAGOS": "Pagos",
    "TOP_SEGURIDAD_TARJETA": "Seguridad de tarjeta",
    "TOP_AFINIDAD_UNIVERSITARIA": "Afinidad universitaria",
    "TOP_VIAJES": "Viajes",
    "TOP_CONCIERGE": "Concierge",
    "TOP_EDUCACION": "Educación",
    "TOP_COMISIONES": "Comisiones y costos",
    "TOP_CANALES_DIGITALES": "Canales digitales",
    "TOP_ATENCION_CLIENTE": "Atención a clientes",
}


@dataclass
class Catalogs:
    domains: dict[str, dict[str, Any]]
    departments: dict[str, dict[str, Any]]
    sensitivities: dict[str, dict[str, Any]]
    compliance_policies: dict[str, dict[str, Any]]


@dataclass
class GenerationResult:
    added_documents: int = 0
    skipped_existing: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


Enricher = Callable[[Path, str, dict[str, Any], Catalogs, str], dict[str, Any]]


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


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_catalog_by_key(path: Path, key: str) -> dict[str, dict[str, Any]]:
    payload = load_json(path)
    values = payload.get("values", [])
    return {
        str(item[key]): item
        for item in values
        if item.get("enabled", True) and item.get(key)
    }


def load_catalogs(catalogs_dir: Path = DEFAULT_CATALOGS_DIR) -> Catalogs:
    return Catalogs(
        domains=load_catalog_by_key(catalogs_dir / "catalog_domains.json", "domain_id"),
        departments=load_catalog_by_key(catalogs_dir / "catalog_departments.json", "dept_id"),
        sensitivities=load_catalog_by_key(
            catalogs_dir / "catalog_sensitivity_levels.json",
            "code",
        ),
        compliance_policies=load_catalog_by_key(
            catalogs_dir / "catalog_compliance_policies.json",
            "code",
        ),
    )


def iter_txt_files(txts_dir: Path) -> list[Path]:
    if not txts_dir.exists():
        return []
    return sorted(
        (
            path
            for path in txts_dir.rglob("*.txt")
            if path.is_file() and not path.name.startswith(".")
        ),
        key=lambda path: normalized_key(str(path.relative_to(txts_dir))),
    )


def build_v2_source(
    source: dict[str, Any],
    *,
    txts_dir: Path,
    catalogs: Catalogs,
    llm_mode: str = "off",
    model: str = DEFAULT_MODEL,
    enricher: Enricher | None = None,
) -> tuple[dict[str, Any], GenerationResult]:
    v2_source = copy.deepcopy(source)
    v2_source["version"] = "bindex.v2-dummy-txts"
    v2_source.setdefault("persons", {}).update(DEMO_PERSON_DIRECTORY)
    v2_source.setdefault("access_overrides", [])
    v2_source.setdefault("documents", [])

    existing_file_names = {
        str(doc.get("file_name", ""))
        for doc in v2_source["documents"]
        if doc.get("file_name")
    }
    next_number = next_doc_number(v2_source["documents"])
    result = GenerationResult()
    new_docs: list[dict[str, Any]] = []

    should_try_llm = llm_mode in {"auto", "required"} and bool(os.getenv("OPENAI_API_KEY"))
    if llm_mode == "required" and not should_try_llm:
        raise RuntimeError("OPENAI_API_KEY is required when --llm-mode required is used.")

    for index, txt_path in enumerate(iter_txt_files(txts_dir), start=1):
        if txt_path.name in existing_file_names:
            result.skipped_existing.append(txt_path.name)
            continue

        text = read_text_file(txt_path)
        doc_id = f"DOC{next_number:03d}"
        next_number += 1
        doc = build_document_from_txt(
            doc_id=doc_id,
            txt_path=txt_path,
            txts_dir=txts_dir,
            text=text,
            catalogs=catalogs,
            sequence=index,
        )

        if should_try_llm:
            llm_enricher = enricher or call_openai_for_txt
            try:
                proposed = llm_enricher(txt_path, text, doc, catalogs, model)
                doc = apply_llm_metadata(doc, proposed, catalogs)
            except Exception as exc:  # noqa: BLE001 - local generation must still produce usable dummy data.
                result.warnings.append(f"{txt_path.name}: LLM fallback used ({exc})")
                if llm_mode == "required":
                    raise

        v2_source["documents"].append(doc)
        new_docs.append(doc)
        existing_file_names.add(txt_path.name)
        result.added_documents += 1

    add_demo_relationships(new_docs)
    add_demo_override(v2_source, new_docs)
    return v2_source, result


def read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return path.read_text(encoding="latin-1")


def next_doc_number(documents: list[dict[str, Any]]) -> int:
    max_number = 0
    for doc in documents:
        match = re.fullmatch(r"DOC(\d+)", str(doc.get("doc_id", "")))
        if match:
            max_number = max(max_number, int(match.group(1)))
    return max_number + 1


def build_document_from_txt(
    *,
    doc_id: str,
    txt_path: Path,
    txts_dir: Path,
    text: str,
    catalogs: Catalogs,
    sequence: int,
) -> dict[str, Any]:
    folder_name = txt_path.parent.name
    domain_id = domain_for_folder(folder_name)
    domain = require_catalog(catalogs.domains, domain_id, "domain")
    department = department_for_domain(domain, catalogs)
    product_name = extract_product_name(text, domain_id)
    title = title_from_file_name(txt_path.name)
    file_date = date_from_file_name(txt_path.name) or "2026-05-19"
    version = version_from_file_name(txt_path.name)
    sensitivity = infer_sensitivity(product_name, domain_id)
    compliance_policy = infer_compliance_policy(product_name, domain_id, sensitivity)
    topics = topics_for_document(product_name, domain_id, text)
    owner_id = "P_AUTO_OWNER" if domain_id == "DOM_CREDITO_AUTO" else "P_TDC_OWNER"
    collection_id, collection_name = DEMO_COLLECTIONS[sequence % len(DEMO_COLLECTIONS)]

    return {
        "doc_id": doc_id,
        "title": title,
        "file_name": txt_path.name,
        "abstract": build_abstract(product_name, domain_id, text),
        "created_at": f"{file_date}T00:00:00",
        "last_modified_at": f"{file_date}T00:00:00",
        "file_type": "TXT",
        "file_size_bytes": str(txt_path.stat().st_size),
        "version": version,
        "sensitivity_level": sensitivity,
        "view_count": str(infer_view_count(product_name, domain_id, sequence)),
        "marked_for_deletion": "False",
        "retention_days_remaining": str(infer_retention_days(sensitivity, file_date)),
        "image_count": "0",
        "title_content_match_score": format_score(infer_title_content_score(product_name, text)),
        "compliance_policy": compliance_policy,
        "url": str(txt_path.relative_to(ROOT_DIR)) if txt_path.is_relative_to(ROOT_DIR) else "",
        "word_count": str(count_words(text)),
        "language": "es",
        "has_pii": "True" if detect_pii_terms(text) else "False",
        "is_scanned": "False",
        "authors": [PERSON_REFS[owner_id], PERSON_REFS["P_COMPLIANCE_ANALYST"]],
        "access": build_access_entries(owner_id),
        "domain": {
            "domain_id": domain["domain_id"],
            "domain_name": domain["domain_name"],
        },
        "department": {
            "dept_id": department["dept_id"],
            "dept_name": department["dept_name"],
        },
        "collection": {
            "collection_id": collection_id,
            "collection_name": collection_name,
        },
        "topics": topics,
        "reviews": [build_review(doc_id, product_name, domain_id, sensitivity)],
        "review_summary": build_review_summary(doc_id, product_name, domain_id),
        "references": [],
        "previous_version": None,
        "org_access_policies": build_org_access_policies(sensitivity, domain_id),
        "owners": [PERSON_REFS[owner_id]],
    }


def domain_for_folder(folder_name: str) -> str:
    normalized = normalized_key(folder_name)
    if normalized not in FOLDER_DOMAIN_MAP:
        raise ValueError(f"Unsupported TXT folder for dummy generation: {folder_name}")
    return FOLDER_DOMAIN_MAP[normalized]


def require_catalog(catalog: dict[str, dict[str, Any]], key: str, label: str) -> dict[str, Any]:
    value = catalog.get(key)
    if not value:
        raise ValueError(f"Missing {label} catalog value: {key}")
    return value


def department_for_domain(domain: dict[str, Any], catalogs: Catalogs) -> dict[str, str]:
    dept_id = domain.get("dept_id") or "DEP001"
    department = catalogs.departments.get(dept_id) or catalogs.departments["DEP001"]
    return {
        "dept_id": department["dept_id"],
        "dept_name": department["dept_name"],
    }


def title_from_file_name(file_name: str) -> str:
    stem = Path(file_name).stem
    if not re.search(r"[_-]v\d+$", stem, flags=re.IGNORECASE):
        stem = f"{stem}_v1"
    normalized = re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_")
    return re.sub(r"_+", "_", normalized)


def date_from_file_name(file_name: str) -> str | None:
    match = re.search(r"(20\d{6})", file_name)
    if not match:
        return None
    value = match.group(1)
    return f"{value[:4]}-{value[4:6]}-{value[6:8]}"


def version_from_file_name(file_name: str) -> str:
    match = re.search(r"[_-]v(\d+)(?:\.[^.]+)?$", file_name, flags=re.IGNORECASE)
    return match.group(1) if match else "1"


def extract_product_name(text: str, domain_id: str) -> str:
    lines = [
        line.strip(" #\t")
        for line in text.splitlines()
        if line.strip(" #\t")
    ]
    if not lines:
        return "Documento sin título"
    if domain_id == "DOM_CREDITO_AUTO":
        for line in lines[:8]:
            key = normalized_key(line)
            if key in {
                "credito automotriz demobank",
                "persona fisica persona fisica con actividad empresarial",
                "descripcion",
            }:
                continue
            return line
    return lines[0]


def build_abstract(product_name: str, domain_id: str, text: str) -> str:
    if domain_id == "DOM_CREDITO_AUTO":
        return (
            f"{product_name} es un documento de Crédito Automotriz DemoBank para orientar la contratación "
            "de financiamiento de vehículos o motos en México. Resume público objetivo, montos, "
            "enganche, plazos, requisitos, seguros obligatorios y procedimiento de contratación en "
            "sucursal o agencia. También incluye documentación requerida, advertencias de capacidad "
            "de pago y conceptos operativos como CAT, historial crediticio, pólizas y atención a "
            "clientes. Es útil para comparar variantes de financiamiento, revisar condiciones "
            "comerciales y demostrar trazabilidad de requisitos, cumplimiento y gobierno documental."
        )
    if "robo" in normalized_key(text) or "extrav" in normalized_key(text):
        security_tail = (
            " Incluye además el proceso de reporte por robo o extravío y controles de seguridad "
            "para reposición, cargos y atención al cliente."
        )
    else:
        security_tail = ""
    return (
        f"{product_name} describe una tarjeta de crédito DemoBank en moneda nacional para compras en "
        "México y el extranjero. El documento resume perfil del cliente, beneficios, promociones, "
        "servicios digitales, cargos recurrentes, requisitos de contratación y formas de pago. "
        "También ayuda a revisar comisiones, documentación soporte, canales de operación y "
        "responsabilidades del tarjetahabiente para evitar intereses o afectaciones al historial "
        f"crediticio.{security_tail} Es una pieza útil para búsqueda comercial, cumplimiento PCI y "
        "comparación entre productos de tarjetas."
    )


def infer_sensitivity(product_name: str, domain_id: str) -> str:
    key = normalized_key(product_name)
    if domain_id == "DOM_TARJETAS_TDC" and any(token in key for token in ["infinite", "platinum"]):
        return "Confidential"
    if domain_id == "DOM_TARJETAS_TDC" and any(token in key for token in ["ipn", "unam", "educacion"]):
        return "Internal"
    if domain_id == "DOM_CREDITO_AUTO" and "consumer finance" in key:
        return "Restricted"
    if domain_id == "DOM_CREDITO_AUTO" and any(token in key for token in ["honda", "acura", "suki"]):
        return "Internal"
    return "Public"


def infer_compliance_policy(product_name: str, domain_id: str, sensitivity: str) -> str:
    key = normalized_key(product_name)
    if domain_id == "DOM_TARJETAS_TDC":
        return "PCI-DSS"
    if sensitivity == "Restricted" or "consumer finance" in key:
        return "CIDA-2026"
    return "LFPDPPP-MX"


def topics_for_document(product_name: str, domain_id: str, text: str) -> list[dict[str, str]]:
    key = normalized_key(f"{product_name} {text}")
    if domain_id == "DOM_CREDITO_AUTO":
        topic_ids = [
            "TOP_CREDITO_AUTOMOTRIZ",
            "TOP_REQUISITOS",
            "TOP_COMISIONES",
            "TOP_ENGANCHE",
            "TOP_SEGURO_AUTO",
        ]
        if "moto" in key:
            topic_ids[-1] = "TOP_MOTOS"
        if any(token in key for token in ["honda", "acura", "suki", "finanzia"]):
            topic_ids.append("TOP_FINANCIAMIENTO_MARCA")
        else:
            topic_ids.append("TOP_PLAZOS")
        return topic_refs(topic_ids[:5])

    topic_ids = [
        "TOP_TARJETA_CREDITO",
        "TOP_COMISIONES",
        "TOP_PAGOS",
        "TOP_CANALES_DIGITALES",
        "TOP_ATENCION_CLIENTE",
    ]
    if any(token in key for token in ["puntos", "recompensas", "descuentos"]):
        topic_ids[2] = "TOP_RECOMPENSAS"
    if any(token in key for token in ["robo", "extrav", "seguridad", "nip"]):
        topic_ids[4] = "TOP_SEGURIDAD_TARJETA"
    if any(token in key for token in ["unam", "ipn"]):
        topic_ids[3] = "TOP_AFINIDAD_UNIVERSITARIA"
    if "educacion" in key or "maestro" in key:
        topic_ids[3] = "TOP_EDUCACION"
    if any(token in key for token in ["viaj", "concierge", "platinum", "infinite"]):
        topic_ids[4] = "TOP_VIAJES"
    return topic_refs(topic_ids[:5])


def topic_refs(topic_ids: list[str]) -> list[dict[str, str]]:
    seen: set[str] = set()
    refs = []
    for topic_id in topic_ids:
        if topic_id in seen:
            continue
        seen.add(topic_id)
        refs.append({"topic_id": topic_id, "topic_name": TOPICS[topic_id]})
    return refs


def infer_view_count(product_name: str, domain_id: str, sequence: int) -> int:
    key = normalized_key(product_name)
    if domain_id == "DOM_TARJETAS_TDC" and any(token in key for token in ["azul", "oro", "platinum"]):
        return 160 + sequence * 3
    if domain_id == "DOM_CREDITO_AUTO" and any(token in key for token in ["honda", "consumer"]):
        return 120 + sequence * 4
    return 60 + sequence * 2


def infer_retention_days(sensitivity: str, last_modified_date: str) -> int:
    _ = last_modified_date
    if sensitivity == "Restricted":
        return 2555
    if sensitivity == "Confidential":
        return 2190
    if sensitivity == "Internal":
        return 1460
    return 1095


def infer_title_content_score(product_name: str, text: str) -> float:
    key = normalized_key(product_name)
    content = normalized_key(text)
    if key and key in content:
        return 0.98
    tokens = [token for token in key.split() if len(token) > 3]
    matches = sum(1 for token in tokens if token in content)
    return min(0.97, 0.86 + matches * 0.03)


def format_score(value: float) -> str:
    return f"{max(0.0, min(1.0, value)):.2f}".rstrip("0").rstrip(".")


def count_words(text: str) -> int:
    return len(re.findall(r"\w+", text, flags=re.UNICODE))


def detect_pii_terms(text: str) -> bool:
    key = normalized_key(text)
    pii_terms = [
        "identificacion oficial",
        "pasaporte",
        "comprobante de domicilio",
        "comprobante de ingresos",
        "recibos de nomina",
        "tarjeta de residente",
        "historial crediticio",
    ]
    return any(term in key for term in pii_terms)


def build_access_entries(owner_id: str) -> list[dict[str, str]]:
    return [
        {**PERSON_REFS[owner_id], "access_level": "OWNER"},
        {**PERSON_REFS["P_COMPLIANCE_ANALYST"], "access_level": "REVIEW"},
        {**PERSON_REFS["P007"], "access_level": "READ"},
    ]


def build_org_access_policies(sensitivity: str, domain_id: str) -> list[dict[str, str]]:
    policies: list[dict[str, str]] = []
    if sensitivity in {"Confidential", "Restricted"}:
        policies.append(
            {
                "org_id": "CORPORATE SECURITY",
                "org_level": "unit",
                "policy": "DENY",
            }
        )
    if domain_id == "DOM_TARJETAS_TDC":
        policies.append(
            {
                "org_id": "ENGINEERING",
                "org_level": "area",
                "policy": "ALLOW",
            }
        )
    return policies


def build_review(doc_id: str, product_name: str, domain_id: str, sensitivity: str) -> dict[str, Any]:
    reviewer = PERSON_REFS["P_COMPLIANCE_ANALYST"]
    rating = "4.4" if sensitivity in {"Public", "Internal"} else "3.8"
    if domain_id == "DOM_CREDITO_AUTO":
        review_text = (
            f"{product_name} aporta buena trazabilidad de requisitos, seguros y condiciones de "
            "contratación. Conviene revisar vigencia comercial antes de usarlo en una respuesta final."
        )
        review_topics = [
            {
                "review_topic_id": "RVT_CREDITO_AUTOMOTRIZ",
                "topic_name": "Crédito automotriz",
                "topic_type": "domain",
            },
            {"review_topic_id": "RVT_REQUISITOS", "topic_name": "Requisitos", "topic_type": "theme"},
            {"review_topic_id": "RVT_SEGURO_AUTO", "topic_name": "Seguro de auto", "topic_type": "theme"},
            {"review_topic_id": "RVT_VIGENCIA", "topic_name": "Vigencia", "topic_type": "risk"},
        ]
    else:
        review_text = (
            f"{product_name} es útil para comparar beneficios, pagos y controles de seguridad de "
            "tarjetas. La clasificación de cumplimiento debe conservarse visible para auditoría."
        )
        review_topics = [
            {
                "review_topic_id": "RVT_TARJETA_CREDITO",
                "topic_name": "Tarjeta de crédito",
                "topic_type": "domain",
            },
            {"review_topic_id": "RVT_PAGOS", "topic_name": "Pagos", "topic_type": "theme"},
            {"review_topic_id": "RVT_CUMPLIMIENTO", "topic_name": "Cumplimiento", "topic_type": "risk"},
            {
                "review_topic_id": "RVT_SEGURIDAD_TARJETA",
                "topic_name": "Seguridad de tarjeta",
                "topic_type": "risk",
            },
        ]
    return {
        "review_id": f"rev-{doc_id}-dummy-v2",
        "reviewer": reviewer,
        "rating": rating,
        "review_text": review_text,
        "reviewed_at": DEMO_REVIEWED_AT,
        "updated_at": DEMO_REVIEWED_AT,
        "review_source": "human",
        "review_status": "active",
        "topics": review_topics,
        "votes": [
            {
                "vote_id": f"vote-{doc_id}-p007",
                "voter": PERSON_REFS["P007"],
                "vote_value": "HELPFUL",
                "voted_at": "2026-05-18T10:00:00+00:00",
                "updated_at": "2026-05-18T10:00:00+00:00",
            }
        ],
    }


def build_review_summary(doc_id: str, product_name: str, domain_id: str) -> dict[str, str]:
    if domain_id == "DOM_CREDITO_AUTO":
        summary = (
            f"Las reviews señalan que {product_name} ayuda a validar requisitos, seguros, plazos y "
            "condiciones de financiamiento, con buena utilidad para análisis de crédito automotriz."
        )
    else:
        summary = (
            f"Las reviews indican que {product_name} facilita comparar beneficios, pagos, seguridad "
            "y cumplimiento de tarjetas de crédito para búsqueda y auditoría documental."
        )
    return {
        "summary_id": f"summary-{doc_id}-reviews",
        "summary_text": summary,
        "generated_at": DEMO_GENERATED_AT,
        "source": "dummy_batch",
        "status": "ready",
        "model_version": "txts-dummy-v2",
    }


def add_demo_relationships(new_docs: list[dict[str, Any]]) -> None:
    auto_anchor = first_doc_for_domain(new_docs, "DOM_CREDITO_AUTO")
    card_anchor = first_doc_for_domain(new_docs, "DOM_TARJETAS_TDC")
    for doc in new_docs:
        domain_id = doc["domain"]["domain_id"]
        if domain_id == "DOM_CREDITO_AUTO" and auto_anchor and doc["doc_id"] != auto_anchor["doc_id"]:
            doc["references"] = [auto_anchor["doc_id"]]
        if domain_id == "DOM_TARJETAS_TDC" and card_anchor and doc["doc_id"] != card_anchor["doc_id"]:
            doc["references"] = [card_anchor["doc_id"]]


def first_doc_for_domain(new_docs: list[dict[str, Any]], domain_id: str) -> dict[str, Any] | None:
    return next((doc for doc in new_docs if doc["domain"]["domain_id"] == domain_id), None)


def add_demo_override(source: dict[str, Any], new_docs: list[dict[str, Any]]) -> None:
    target = next(
        (
            doc
            for doc in new_docs
            if doc["sensitivity_level"] in {"Restricted", "Confidential"}
            and any(policy.get("policy") == "DENY" for policy in doc.get("org_access_policies", []))
        ),
        None,
    )
    if not target:
        return

    override_id = f"OVR_{target['doc_id']}_COMPLIANCE_REVIEW_P007"
    existing_ids = {
        str(override.get("override_id"))
        for override in source.get("access_overrides", [])
    }
    if override_id in existing_ids:
        return
    source.setdefault("access_overrides", []).append(
        {
            "override_id": override_id,
            "person_id": "P007",
            "doc_id": target["doc_id"],
            "override_type": "COMPLIANCE_REVIEW",
            "access_level": "READ",
            "reason": "Mock de revisión controlada para validar documentos sensibles del dataset v2.",
            "approved_by": "P_RESPONSABLE_TBD",
            "valid_from": "2026-05-19T00:00:00+00:00",
            "valid_until": "2026-12-31T23:59:59+00:00",
            "active": "true",
        }
    )


def build_prompt(txt_path: Path, text: str, doc: dict[str, Any], catalogs: Catalogs) -> str:
    compact_catalogs = {
        "domains": list(catalogs.domains.values()),
        "sensitivity_levels": list(catalogs.sensitivities.values()),
        "compliance_policies": list(catalogs.compliance_policies.values()),
    }
    excerpt = compact_whitespace(text)[:6000]
    return f"""
Eres un analista senior de documentación bancaria para Bindex.
Refina metadata para un documento TXT ya clasificado por carpeta. Devuelve solo JSON válido.

Reglas:
- No cambies el dominio si no hay evidencia extrema; la carpeta ya define el dominio.
- El abstract debe estar en español, ser claro para búsqueda documental enterprise y no mencionar GraphRAG.
- Usa entre 3 y 5 topics. Puedes reutilizar topic_id existentes o proponer TOP_* estable.
- sensitivity_level y compliance_policy deben existir en los catálogos.

Archivo: {txt_path.name}
Metadata inicial: {json.dumps(doc, ensure_ascii=False)}
Catálogos: {json.dumps(compact_catalogs, ensure_ascii=False)}
Contenido TXT:
{excerpt}
""".strip()


def metadata_response_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "abstract": {"type": "string"},
            "sensitivity_level": {"type": "string"},
            "compliance_policy": {"type": "string"},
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
            "warnings": {"type": "array", "items": {"type": "string"}},
        },
        "required": [
            "abstract",
            "sensitivity_level",
            "compliance_policy",
            "topics",
            "warnings",
        ],
    }


def call_openai_for_txt(
    txt_path: Path,
    text: str,
    doc: dict[str, Any],
    catalogs: Catalogs,
    model: str,
) -> dict[str, Any]:
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("Falta instalar la dependencia 'openai'.") from exc

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Falta OPENAI_API_KEY.")

    client = OpenAI(api_key=api_key, base_url=os.getenv("OPENAI_BASE_URL") or None)
    response = client.responses.create(
        model=model,
        input=[
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": build_prompt(txt_path, text, doc, catalogs)},
                ],
            }
        ],
        text={
            "format": {
                "type": "json_schema",
                "name": "bindex_txt_metadata_enrichment",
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

    output = response.get("output", []) if isinstance(response, dict) else getattr(response, "output", [])
    for item in output:
        content = item.get("content", []) if isinstance(item, dict) else getattr(item, "content", [])
        for part in content:
            text = part.get("text") if isinstance(part, dict) else getattr(part, "text", None)
            if text:
                return json.loads(text)
    raise ValueError("OpenAI no devolvió JSON interpretable.")


def apply_llm_metadata(
    doc: dict[str, Any],
    proposed: dict[str, Any],
    catalogs: Catalogs,
) -> dict[str, Any]:
    updated = copy.deepcopy(doc)
    if isinstance(proposed.get("abstract"), str) and proposed["abstract"].strip():
        updated["abstract"] = proposed["abstract"].strip()

    sensitivity = proposed.get("sensitivity_level")
    if isinstance(sensitivity, str) and sensitivity in catalogs.sensitivities:
        updated["sensitivity_level"] = sensitivity

    compliance_policy = proposed.get("compliance_policy")
    if isinstance(compliance_policy, str) and compliance_policy in catalogs.compliance_policies:
        updated["compliance_policy"] = compliance_policy

    topics = normalize_topics(proposed.get("topics"))
    if topics:
        updated["topics"] = topics[:5]
    return updated


def normalize_topics(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            continue
        topic_name = str(item.get("topic_name") or item.get("name") or "").strip()
        topic_id = str(item.get("topic_id") or "").strip()
        if not topic_name:
            continue
        topic_id = topic_id or slug_topic_id(topic_name)
        if topic_id in seen:
            continue
        seen.add(topic_id)
        normalized.append({"topic_id": topic_id, "topic_name": topic_name})
    return normalized


def slug_topic_id(topic_name: str) -> str:
    return f"TOP_{normalized_key(topic_name).upper().replace(' ', '_')[:48] or 'TBD'}"


def compact_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def normalized_key(value: str) -> str:
    without_accents = "".join(
        char
        for char in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(char)
    )
    normalized = "".join(
        char if char.isalnum() else " "
        for char in without_accents.lower()
    ).strip()
    return " ".join(normalized.split())


def validate_or_raise(payload: dict[str, Any], catalogs_dir: Path) -> None:
    result = validate_source_payload(payload, catalogs_dir=catalogs_dir)
    result.raise_for_errors()


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Genera source_dummy_sample_v2.json desde data/input/txts.",
    )
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE_PATH)
    parser.add_argument("--txts-dir", type=Path, default=DEFAULT_TXTS_DIR)
    parser.add_argument("--catalogs-dir", type=Path, default=DEFAULT_CATALOGS_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--llm-mode",
        choices=["off", "auto", "required"],
        default="auto",
        help="off: heurístico; auto: usa OpenAI si hay API key; required: falla si no hay LLM.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    load_env_file(ROOT_DIR / ".env")

    source = load_json(args.source)
    catalogs = load_catalogs(args.catalogs_dir)
    v2_source, result = build_v2_source(
        source,
        txts_dir=args.txts_dir,
        catalogs=catalogs,
        llm_mode=args.llm_mode,
        model=args.model,
    )
    validate_or_raise(v2_source, args.catalogs_dir)
    write_json(args.output, v2_source)

    display_output = args.output.relative_to(ROOT_DIR) if args.output.is_absolute() else args.output
    print(f"Output: {display_output}")
    print(f"Added documents: {result.added_documents}")
    print(f"Skipped existing: {len(result.skipped_existing)}")
    if result.warnings:
        print("Warnings:")
        for warning in result.warnings:
            print(f"- {warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
