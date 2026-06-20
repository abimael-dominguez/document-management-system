"""
build_property_graph.py
=================
Construye los CSVs de un Property Graph a partir de un JSON fuente
con metadatos documentales estructurados.

Un Property Graph representa entidades como nodos y conexiones como relaciones;
ambos pueden tener propiedades propias. Este formato permite cargar documentos,
personas, reviews, permisos, colecciones y embeddings en motores de grafo como
Neo4j sin depender de tablas analiticas desnormalizadas.

Fuente primaria actual:
    data/input/source_dummy_sample_v2.json.

INPUT:
    Ruta:
        data/input/source_dummy_sample_v2.json

    Diccionario esperado (resumen):
        {
            "version": "bindex.v1",
            "persons": {
                "<person_id>": {
                    "organization_area":    str,   # Nombre del area del catalogo org. (ej. "CHAIR")
                    "organization_unit":    str,   # Nombre de la unidad (ej. "DATA ARCHITECTURE")
                    "organization_subunit": str    # Nombre de la subunidad (ej. "ANALISIS")
                }
            },
            "access_overrides": [
                {
                    "override_id":  str,
                    "person_id":    str,
                    "doc_id":       str,
                    "override_type": str,  # BREAK_GLASS | AUDIT | LEGAL_HOLD | SECURITY_INVESTIGATION | COMPLIANCE_REVIEW | JUSTIFIED_ACCESS_REQUEST
                    "access_level":  str,
                    "reason":        str,
                    "approved_by":   str,
                    "valid_from":    str,
                    "valid_until":   str,
                    "active":        str|bool
                }
            ],
            "documents": [
                {
                    "doc_id": str,
                    "title": str,
                    "abstract": str,
                    "created_at": str,
                    "last_modified_at": str,   # timestamp ISO 8601, ej. "2024-05-27T00:00:00"
                    "file_type": str,
                    "file_size_bytes": str|int,
                    "version": str,
                    "sensitivity_level": str,
                    "view_count": str|int,
                    "marked_for_deletion": str|bool,
                    "retention_days_remaining": str|int,
                    "image_count": str|int,
                    "title_content_match_score": str|float,
                    "compliance_policy": str,
                    "url": str,
                    "word_count": str|int,
                    "language": str,
                    "has_pii": str|bool,
                    "is_scanned": str|bool,
                    "lifecycle_status": str|null,      # opcional; catalogo de ciclo de vida
                    "legal_hold": str|bool|null,       # opcional; bandera documental
                    "is_externally_visible": str|bool|null,
                    "review_required": str|bool|null,
                    "source_system": str|null,         # opcional; sistema origen canonico
                    "source_path": str|null,
                    "encryption_method": str|null,     # opcional; catalogo de cifrado/proteccion
                    "tags": [str],                     # opcional; etiquetas no jerarquicas
                    "metadata_extra": dict,            # opcional; campos origen no canonicos
                    "owners": [{"person_id": str, "name": str, "email": str}],
                    "authors": [{"person_id": str, "name": str, "email": str}],
                    "access": [{"person_id": str, "name": str, "email": str, "access_level": str}],
                    "domain": {"domain_id": str, "domain_name": str},
                    "department": {"dept_id": str, "dept_name": str},
                    "topics": [{"topic_id": str, "topic_name": str}],
                    "reviews": [
                        {
                            "review_id": str,
                            "reviewer": {"person_id": str, "name": str, "email": str},
                            "rating": str|float,
                            "review_text": str,
                            "reviewed_at": str,
                            "votes": [
                                {
                                    "vote_id": str,
                                    "voter": {"person_id": str, "name": str, "email": str},
                                    "is_helpful": str|bool,
                                    "voted_at": str
                                }
                            ]
                        }
                    ],
                    "references": [str],
                    "previous_version": str|null,
                    "org_access_policies": [
                        {
                            "org_id":    str,   # Nombre exacto del area/unidad/subunidad del catalogo
                            "org_level": str,   # "area" | "unit" | "subunit"
                            "policy":    str    # "ALLOW" | "DENY"
                        }
                    ]
                }
            ]
        }

    OUTPUT:
    Se generan CSVs de nodos y relaciones para documentos, reviews,
    summaries de reviews, topics de reviews, permisos, colecciones y embeddings.

    Nodos:
        nodes_documents.csv      -> doc_id, title, abstract, created_at,
                                    last_modified_at, file_type, file_size_bytes,
                                    version, sensitivity_level, view_count,
                                    marked_for_deletion, retention_days_remaining,
                                    image_count, title_content_match_score,
                                    compliance_policy, url, word_count, language,
                                    has_pii, is_scanned, lifecycle_status,
                                    legal_hold, is_externally_visible,
                                    review_required, source_system, source_path,
                                    encryption_method, tags, metadata_extra
        nodes_persons.csv        -> person_id, name, email, role,
                                    organization_area, organization_unit,
                                    organization_subunit
        nodes_topics.csv         -> topic_id, topic_name, topic_slug
        nodes_domains.csv        -> domain_id, domain_name
        nodes_departments.csv    -> dept_id, dept_name
        nodes_reviews.csv        -> review_id, doc_id, reviewer_person_id,
                                    rating, review_text, reviewed_at,
                                    updated_at, review_source, review_status
        nodes_review_summaries.csv -> summary batch-owned por documento
        nodes_review_topics.csv  -> topics/entities extraidos de reviews
        nodes_embeddings.csv     -> capa operativa/control para decidir que
                        embebes, cuando, por que y con que modelo
        nodes_collections.csv    -> colecciones unicas para ingesta y refresh
        nodes_embeddings_vectors.csv -> respaldo/puente para valores vectoriales
                        generados por batch externo

    Relaciones:
        edges_owned_by.csv          -> doc_id, person_id
        edges_authored_by.csv       -> doc_id, person_id
        edges_has_access.csv        -> person_id, doc_id, access_level
        edges_review_written_by.csv -> person_id, review_id
        edges_reviewed_document.csv -> review_id, doc_id
        edges_review_votes.csv      -> vote_id, voter_person_id, review_id,
                                       vote_value, voted_at, updated_at
        edges_review_summary_document.csv -> summary_id, doc_id
        edges_review_mentions_topic.csv -> review_id, review_topic_id
        edges_in_collection.csv      -> doc_id, collection_id, file_name,
                                       file_type, created_at, last_modified_at
        edges_has_topic.csv         -> doc_id, topic_id
        edges_belongs_to_domain.csv -> doc_id, domain_id
        edges_belongs_to_dept.csv   -> doc_id, dept_id
        edges_references.csv            -> from_doc_id, to_doc_id
        edges_previous_version.csv      -> new_doc_id, old_doc_id
        edges_accessible_by_org.csv     -> doc_id, org_id, org_level, policy
        edges_access_overrides.csv      -> override_id, person_id, doc_id,
                                           override_type, access_level, reason,
                                           approved_by, valid_from, valid_until,
                                           active

Nodos operativos y categorias permitidas
=======================================

nodes_embeddings.csv (operativa/control)
    Decide que se vectoriza, por que y con que version/modelo.

    Categorias recomendadas:
        content_type:
            - abstract
            - reviews_summary

        dirty_reason:
            - initial_load
            - content_changed
            - model_upgrade
            - on_demand
            - hot_document
            - scheduled_refresh

nodes_collections.csv (operativa/control)
    Define colecciones unicas de ingesta incremental y politica de refresco por
    grupos. La pertenencia de documentos a colecciones se expresa en
    edges_in_collection.csv.

    Categorias recomendadas:
        source_type:
            - pdf
            - docx
            - sheets
            - slides
            - csv
            - other

        refresh_policy:
            - incremental_on_change_or_demand
            - incremental_on_change
            - on_demand_only
            - scheduled_daily
            - scheduled_weekly

nodes_embeddings_vectors.csv (respaldo)
    Archivo opcional para conservar copia tabular de vectores generados por el
    batch externo. El runtime de busqueda debe usar vector DB; este CSV sirve
    para auditoria, portabilidad y recuperacion.

Estructura refinada de nodos y atributos
========================================

Nodo principal: Document
    Representa el activo central del grafo: un documento con metadatos de
    ciclo de vida, gobernanza y calidad.

    Atributos (nodes_documents.csv):
        doc_id                    - ID unico del documento.
        title                     - Titulo del documento.
        abstract                  - Resumen o fragmento representativo.
        created_at                - Timestamp ISO 8601 de creacion del documento.
        last_modified_at          - Timestamp ISO 8601 de ultima modificacion (ej. 2024-05-27T14:30:00).
                                    [tiempo real] — se actualiza desde el backend/frontal.
        file_type                 - Tipo de archivo (ej. PDF, DOCX).
        file_size_bytes           - Tamano del archivo en bytes.
        version                   - Version logica del documento.
        sensitivity_level         - Clasificacion de sensibilidad (ej. Public, Internal,
                                    Private, Confidential).
        view_count                - Numero de visualizaciones acumuladas.
        marked_for_deletion       - Indicador de baja o destruccion futura.
        retention_days_remaining  - Dias restantes de retencion.
        image_count               - Cantidad de imagenes detectadas.
        title_content_match_score - Similaridad titulo vs contenido (0.0 a 1.0).
        compliance_policy         - Politica normativa aplicable (ej. GDPR, SOX).
        url                       - Enlace de acceso o referencia al documento.
        word_count                - Conteo de palabras del contenido.
        language                  - Idioma principal detectado (ej. es, en).
        has_pii                   - Indicador de presencia de datos personales.
        is_scanned                - Indicador de documento escaneado (sin texto nativo).

Nodos conectados (metadatos relacionales):
    Person
        Individuo que interactua con un documento (owners, authors, reviewer o voter).
        Atributos: person_id, name, email, organization_area, organization_unit,
                   organization_subunit.
        Nota: los campos organization_* se leen del diccionario top-level "persons"
        en source_dummy_sample_v2.json, no de las ocurrencias embebidas del objeto persona.

    Topic
        Etiqueta semantica o tema del documento.
        Atributos: topic_id, topic_name, topic_slug.
        Nota: topic_slug se deriva automaticamente para busqueda/matching
        tolerante a acentos sin exigirlo en el JSON fuente.

    Domain
        Agrupacion de negocio de alto nivel a la que pertenece el documento.
        Atributos: domain_id, domain_name.

    Department
        Unidad organizacional responsable del documento.
        Atributos: dept_id, dept_name.

Relaciones (edges):
    (Document)-[:AUTHORED_BY]->(Person)
        El documento fue redactado por la persona.
        CSV: edges_authored_by.csv

    (Document)-[:OWNED_BY]->(Person)
        La persona es responsable principal del documento.
        CSV: edges_owned_by.csv

    (Person)-[:WROTE_REVIEW]->(Review)
        La persona redacto o genero una resena del documento.
        CSV: edges_review_written_by.csv

    (Review)-[:REVIEWS]->(Document)
        La resena evalua un documento especifico.
        CSV: edges_reviewed_document.csv

    (Review {review_id, rating, review_text, reviewed_at, updated_at, review_source, review_status})
        La resena existe como nodo propio para auditoria, versionado logico,
        moderacion, embeddings y analitica de calidad.
        CSV: nodes_reviews.csv

    (Person)-[:VOTED_ON {vote_id, vote_value, voted_at, updated_at}]->(Review)
        La persona voto si una resena fue util o no. La combinacion
        review_id + voter_person_id debe ser unica; si llega mas de un voto
        del mismo usuario para la misma resena, se conserva el mas reciente.
        CSV: edges_review_votes.csv

    (Person)-[:HAS_ACCESS {access_level}]->(Document)
        La persona tiene permiso de acceso (ej. READ, WRITE).
        CSV: edges_has_access.csv

    (Document)-[:HAS_TOPIC]->(Topic)
        El documento esta etiquetado con un tema.
        CSV: edges_has_topic.csv

    (Document)-[:BELONGS_TO_DOMAIN]->(Domain)
        El documento pertenece a un dominio de negocio.
        CSV: edges_belongs_to_domain.csv

    (Document)-[:BELONGS_TO_DEPT]->(Department)
        El documento pertenece a un departamento.
        CSV: edges_belongs_to_dept.csv

    (Document)-[:REFERENCES]->(Document)
        El documento referencia a otro documento.
        CSV: edges_references.csv

    (Document)-[:PREVIOUS_VERSION]->(Document)
        El documento apunta a su version anterior.
        CSV: edges_previous_version.csv

    (Document)-[:IN_COLLECTION]->(Collection)
        El documento pertenece a una coleccion de ingesta/refresco.
        Las propiedades de archivo y fechas quedan en la relacion para evitar
        duplicar nodos Collection.
        CSV: edges_in_collection.csv

    (Document)-[:ORG_ACCESS_POLICY {org_level, policy}]->(OrgArea|OrgUnit|OrgSubunit ref por org_id)
        El documento tiene una politica de acceso para un area/unidad/subunidad org.
        CSV: edges_accessible_by_org.csv

    (Person)-[:ACCESS_OVERRIDE {override_id, override_type, access_level, reason, approved_by, valid_from, valid_until, active}]->(Document)
        Acceso excepcional, temporal y auditable que puede superar un DENY
        organizacional solo cuando esta activo, aprobado y justificado.
        CSV: edges_access_overrides.csv

Control de Acceso por Area Organizacional (ABAC)
================================================

edges_accessible_by_org.csv implementa ABAC (Attribute-Based Access Control).
Permite restringir o garantizar acceso a documentos a nivel de area organizacional
completa, sin necesidad de listar individuos.

Campos:
    doc_id    - ID del documento a proteger.
    org_id    - Nombre exacto del area/unidad/subunidad segun el catalogo
                catalog-organization-area-unit-subunit.json.
    org_level - Granularidad de la politica: "area" | "unit" | "subunit"
    policy    - "ALLOW" acceso permitido | "DENY" acceso bloqueado

Como poblar este CSV:
    1. Identificar el documento y el area org. a restringir.
    2. Copiar el nombre exacto del area desde catalog-organization-area-unit-subunit.json.
    3. Anadir una fila en org_access_policies del documento en source_dummy_sample_v2.json.
    4. Regenerar los CSVs con: python3 -m data_pipeline.build_property_graph

    Ejemplo — bloquear un area completa:
        {"org_id": "DemoBank FOUNDATION", "org_level": "area", "policy": "DENY"}

    Ejemplo — restringir solo a una unidad especifica:
        {"org_id": "DATA ARCHITECTURE", "org_level": "unit", "policy": "ALLOW"}
        {"org_id": "ANALISIS",           "org_level": "subunit", "policy": "ALLOW"}

Logica de evaluacion en la app (orden de precedencia deny-first):
    1. Si existe override activo, aprobado, vigente y justificado -> PERMITIR segun access_level y registrar auditoria reforzada
    2. Si doc tiene DENY para organization_subunit                -> DENEGAR
    3. Si doc tiene DENY para organization_unit                   -> DENEGAR
    4. Si doc tiene DENY para organization_area                   -> DENEGAR
    5. Si person_id esta en edges_has_access                      -> usar ese access_level
    6. Si doc tiene ALLOW para algun nivel org. de la persona     -> PERMITIR READ
    7. Sin politica org. definida                                 -> acceder segun sensitivity_level del doc

Caso de uso de ciberseguridad — bloqueo temporal por actividad sospechosa:
    Cuando se detecta actividad anomala en un area y no se identifica al usuario exacto:
    1. Anadir en source_dummy_sample_v2.json del documento afectado:
           {"org_id": "<AREA_SOSPECHOSA>", "org_level": "area", "policy": "DENY"}
    2. Regenerar CSVs. El bloqueo es inmediato para todos los miembros del area.
    3. La app lo refleja en la proxima consulta sin cambios de codigo.
    4. Para levantar el bloqueo: eliminar la fila y regenerar los CSVs.
    Nota: DENY organizacional supera accesos individuales normales. Para
    continuar una investigacion interna se debe usar edges_access_overrides.csv
    con caducidad, aprobacion y motivo.

Notas:
    - El script no genera source_dummy_sample_v2.json; solo lo consume y lo aplana a CSV.
    - Person, Topic, Domain y Department se deduplican por ID durante la regeneracion.

Uso:
    python3 -m data_pipeline.build_property_graph
    python3 -m data_pipeline.build_property_graph --source data/input/source_dummy_sample_v2.json
"""

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data_pipeline.application.services.source_validator import validate_source_payload


DEFAULT_SOURCE_PATH = ROOT_DIR / "data" / "input" / "source_dummy_sample_v2.json"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "data" / "output"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Construye CSVs de Property Graph desde un JSON fuente Bindex.",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE_PATH,
        help="Ruta del JSON fuente. Default: data/input/source_dummy_sample_v2.json.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directorio de salida de CSVs. Default: data/output.",
    )
    return parser


ARGS = build_arg_parser().parse_args()
SOURCE_PATH = ARGS.source
OUTPUT_DIR = ARGS.output_dir


def save_csv(filename: str, rows: list[dict], fieldnames: list[str]) -> None:
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"  {filename}: {len(rows)} filas")


def make_slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", ascii_value.lower()).strip("_")
    return re.sub(r"_+", "_", slug)


# --- Carga fuente de verdad ---
with SOURCE_PATH.open("r", encoding="utf-8") as f:
    source_payload = json.load(f)

validation_result = validate_source_payload(source_payload)
validation_result.raise_for_errors()

documents = source_payload.get("documents", [])
person_org_contexts: dict[str, dict] = source_payload.get("persons", {})
access_overrides: list[dict] = source_payload.get("access_overrides", [])

# --- Colecciones de nodos (deduplicadas por id) ---
nodes_documents: list[dict] = []
nodes_persons:   dict[str, dict] = {}
nodes_topics:    dict[str, dict] = {}
nodes_domains:   dict[str, dict] = {}
nodes_departments: dict[str, dict] = {}
nodes_embeddings: list[dict] = []
nodes_collections: dict[str, dict] = {}
nodes_embeddings_vectors: list[dict] = []
nodes_reviews: list[dict] = []
nodes_review_summaries: list[dict] = []
nodes_review_topics: dict[str, dict] = {}

# --- Colecciones de edges ---
edges_owned_by:         list[dict] = []
edges_authored_by:      list[dict] = []
edges_has_access:       list[dict] = []
edges_review_written_by: list[dict] = []
edges_reviewed_document: list[dict] = []
edges_review_votes_by_key: dict[tuple[str, str], dict] = {}
edges_review_summary_document: list[dict] = []
edges_review_mentions_topic: list[dict] = []
edges_in_collection: list[dict] = []
edges_has_topic:        list[dict] = []
edges_belongs_to_domain: list[dict] = []
edges_belongs_to_dept: list[dict] = []
edges_references:        list[dict] = []
edges_previous_version:  list[dict] = []
edges_accessible_by_org: list[dict] = []
edges_access_overrides: list[dict] = []
edges_document_embeddings: list[dict] = []
edges_embedding_vectors: list[dict] = []

DOC_FIELDS = [
    "doc_id", "title", "file_name", "abstract", "created_at", "last_modified_at",
    "file_type", "file_size_bytes", "version", "sensitivity_level",
    "view_count", "marked_for_deletion", "retention_days_remaining",
    "image_count", "title_content_match_score", "compliance_policy", "url",
    "word_count", "language", "has_pii", "is_scanned", "lifecycle_status",
    "legal_hold", "is_externally_visible", "review_required", "source_system",
    "source_path", "encryption_method", "tags", "metadata_extra",
]

EMBED_FIELDS = [
    "embedding_id", "doc_id", "content_type", "source_text", "source_text_hash",
    "embedding_model", "embedding_version", "embedding_updated_at",
    "content_fingerprint", "dirty_reason", "priority_score", "review_count", "avg_rating",
]

COLLECTION_FIELDS = [
    "collection_id", "collection_name", "source_type", "ingestion_batch",
    "refresh_policy", "active",
]

IN_COLLECTION_FIELDS = [
    "doc_id", "collection_id", "file_name", "file_type", "created_at",
    "last_modified_at",
]

VECTOR_FIELDS = [
    "embedding_id", "doc_id", "content_type", "vector_store", "vector_id",
    "vector_dims", "vector_status", "vector_generated_at", "vector_values",
]

REVIEW_FIELDS = [
    "review_id", "doc_id", "reviewer_person_id", "rating", "review_text",
    "reviewed_at", "updated_at", "review_source", "review_status",
]

REVIEW_WRITTEN_BY_FIELDS = ["person_id", "review_id"]
REVIEWED_DOCUMENT_FIELDS = ["review_id", "doc_id"]
REVIEW_VOTE_FIELDS = [
    "vote_id", "voter_person_id", "review_id", "vote_value",
    "voted_at", "updated_at",
]

REVIEW_SUMMARY_FIELDS = [
    "summary_id", "doc_id", "summary_text", "generated_at", "source",
    "status", "model_version",
]

REVIEW_TOPIC_FIELDS = [
    "review_topic_id", "topic_name", "topic_slug", "topic_type",
]

REVIEW_SUMMARY_DOCUMENT_FIELDS = ["summary_id", "doc_id"]
REVIEW_MENTIONS_TOPIC_FIELDS = ["review_id", "review_topic_id"]
DOCUMENT_EMBEDDING_FIELDS = ["doc_id", "embedding_id"]
EMBEDDING_VECTOR_FIELDS = ["embedding_id"]

ACCESS_OVERRIDE_FIELDS = [
    "override_id", "person_id", "doc_id", "override_type", "access_level",
    "reason", "approved_by", "valid_from", "valid_until", "active",
]

EMBED_MODEL = "pending_external_vectorizer"
EMBED_VERSION = "v1"
# Placeholder estable para que los CSVs versionados sean deterministas.
# La app/pipeline de vectorizacion debe reemplazarlo con el timestamp real.
EMBEDDING_UPDATED_AT = "1970-01-01T00:00:00+00:00"
INGESTION_BATCH = f"{source_payload.get('version', 'bindex.unknown')}-{datetime.now(timezone.utc).strftime('%Y%m%d')}"


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def to_int(value: object) -> int:
    try:
        return int(str(value).strip())
    except (ValueError, TypeError):
        return 0


def normalize_vote_value(value: object) -> str:
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes", "y", "helpful"}:
        return "HELPFUL"
    if normalized in {"false", "0", "no", "n", "not_helpful"}:
        return "NOT_HELPFUL"
    return ""


def to_json_cell(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def register_person(person_ref: dict) -> None:
    person_id = person_ref.get("person_id", "")
    if person_id and person_id not in nodes_persons:
        person_profile = person_org_contexts.get(person_id, {})
        nodes_persons[person_id] = {
            "person_id":             person_id,
            "name":                  person_ref.get("name") or person_profile.get("name", ""),
            "email":                 person_ref.get("email") or person_profile.get("email", ""),
            "role":                  person_ref.get("role") or person_profile.get("role", ""),
            "organization_area":     person_profile.get("organization_area", ""),
            "organization_unit":     person_profile.get("organization_unit", ""),
            "organization_subunit":  person_profile.get("organization_subunit", ""),
        }


for doc in documents:
    doc_id = doc["doc_id"]

    # Nodo Document
    document_row = {k: doc.get(k, "") for k in DOC_FIELDS}
    document_row["tags"] = to_json_cell(doc.get("tags", []))
    document_row["metadata_extra"] = to_json_cell(doc.get("metadata_extra", {}))
    nodes_documents.append(document_row)

    # Owners
    for owner in doc.get("owners", []):
        register_person(owner)
        if owner.get("person_id"):
            edges_owned_by.append({"doc_id": doc_id, "person_id": owner["person_id"]})

    # Authors
    for author in doc.get("authors", []):
        register_person(author)
        if author.get("person_id"):
            edges_authored_by.append({"doc_id": doc_id, "person_id": author["person_id"]})

    # Access
    for access_entry in doc.get("access", []):
        register_person(access_entry)
        if access_entry.get("person_id"):
            edges_has_access.append({
                "person_id":   access_entry["person_id"],
                "doc_id":      doc_id,
                "access_level": access_entry.get("access_level", ""),
            })

    # Domain
    domain = doc.get("domain", {})
    domain_id = domain.get("domain_id", "")
    if domain_id and domain_id not in nodes_domains:
        nodes_domains[domain_id] = {"domain_id": domain_id, "domain_name": domain.get("domain_name", "")}
    if domain_id:
        edges_belongs_to_domain.append({"doc_id": doc_id, "domain_id": domain_id})

    # Department
    department = doc.get("department", {})
    dept_id = department.get("dept_id", "")
    if dept_id and dept_id not in nodes_departments:
        nodes_departments[dept_id] = {"dept_id": dept_id, "dept_name": department.get("dept_name", "")}
    if dept_id:
        edges_belongs_to_dept.append({"doc_id": doc_id, "dept_id": dept_id})

    # Topics
    for topic in doc.get("topics", []):
        topic_id = topic.get("topic_id", "")
        topic_name = topic.get("topic_name", "")
        if topic_id and topic_id not in nodes_topics:
            nodes_topics[topic_id] = {
                "topic_id": topic_id,
                "topic_name": topic_name,
                "topic_slug": make_slug(topic_name or topic_id.replace("TOP_", "")),
            }
        if topic_id:
            edges_has_topic.append({"doc_id": doc_id, "topic_id": topic_id})

    # Reviews + votes
    review_rows: list[dict] = []
    for review in doc.get("reviews", []):
        reviewer = review.get("reviewer", {})
        register_person(reviewer)
        review_id = review.get("review_id", "")
        reviewer_person_id = reviewer.get("person_id", "")
        review_row = {
            "review_id":          review_id,
            "doc_id":             doc_id,
            "reviewer_person_id": reviewer_person_id,
            "rating":             review.get("rating", ""),
            "review_text":        review.get("review_text", ""),
            "reviewed_at":        review.get("reviewed_at", ""),
            "updated_at":         review.get("updated_at", review.get("reviewed_at", "")),
            "review_source":      review.get("review_source", "human"),
            "review_status":      review.get("review_status", "active"),
        }
        review_rows.append(review_row)
        if review_id:
            nodes_reviews.append(review_row)
            if reviewer_person_id:
                edges_review_written_by.append({"person_id": reviewer_person_id, "review_id": review_id})
            edges_reviewed_document.append({"review_id": review_id, "doc_id": doc_id})
            for review_topic in review.get("topics", []):
                review_topic_id = review_topic.get("review_topic_id", "")
                topic_name = review_topic.get("topic_name", "")
                if review_topic_id and review_topic_id not in nodes_review_topics:
                    nodes_review_topics[review_topic_id] = {
                        "review_topic_id": review_topic_id,
                        "topic_name": topic_name,
                        "topic_slug": make_slug(topic_name or review_topic_id.replace("RVT_", "")),
                        "topic_type": review_topic.get("topic_type", "theme"),
                    }
                if review_topic_id:
                    edges_review_mentions_topic.append({
                        "review_id": review_id,
                        "review_topic_id": review_topic_id,
                    })
        for vote in review.get("votes", []):
            voter = vote.get("voter", {})
            register_person(voter)
            voter_person_id = voter.get("person_id", "")
            if not review_id or not voter_person_id:
                continue
            raw_vote_value = vote.get("vote_value") if vote.get("vote_value") is not None else vote.get("is_helpful", "")
            vote_row = {
                "vote_id":         vote.get("vote_id", ""),
                "voter_person_id": voter_person_id,
                "review_id":       review_id,
                "vote_value":      normalize_vote_value(raw_vote_value),
                "voted_at":        vote.get("voted_at", ""),
                "updated_at":      vote.get("updated_at", vote.get("voted_at", "")),
            }
            vote_key = (review_id, voter_person_id)
            current_vote = edges_review_votes_by_key.get(vote_key)
            if current_vote is None or vote_row["updated_at"] >= current_vote.get("updated_at", ""):
                edges_review_votes_by_key[vote_key] = vote_row

    # References
    for ref_id in doc.get("references", []):
        edges_references.append({"from_doc_id": doc_id, "to_doc_id": ref_id})

    # Previous version
    previous_doc_id = doc.get("previous_version")
    if previous_doc_id:
        edges_previous_version.append({"new_doc_id": doc_id, "old_doc_id": previous_doc_id})

    # Org access policies
    for org_policy in doc.get("org_access_policies", []):
        if org_policy.get("org_id") and org_policy.get("policy"):
            edges_accessible_by_org.append({
                "doc_id":    doc_id,
                "org_id":    org_policy["org_id"],
                "org_level": org_policy.get("org_level", "area"),
                "policy":    org_policy["policy"],
            })

    # Embeddings manifest rows (metadata only; vectors are external)
    abstract_text = str(doc.get("abstract", "")).strip()
    review_count = len(review_rows)
    avg_rating = (
        round(sum(float(review_row.get("rating") or 0) for review_row in review_rows) / review_count, 3)
        if review_count > 0 else 0.0
    )
    reviews_summary = " | ".join(
        str(review_row.get("review_text", "")).strip()
        for review_row in review_rows
        if str(review_row.get("review_text", "")).strip()
    )
    review_summary = doc.get("review_summary")
    if review_summary:
        summary_id = review_summary.get("summary_id", f"summary-{doc_id}-reviews")
        summary_text = str(review_summary.get("summary_text", "")).strip()
        nodes_review_summaries.append({
            "summary_id": summary_id,
            "doc_id": doc_id,
            "summary_text": summary_text,
            "generated_at": review_summary.get("generated_at", ""),
            "source": review_summary.get("source", "batch"),
            "status": review_summary.get("status", "ready"),
            "model_version": review_summary.get("model_version", ""),
        })
        edges_review_summary_document.append({"summary_id": summary_id, "doc_id": doc_id})
        if summary_text:
            reviews_summary = summary_text
    fingerprint_text = "||".join([
        str(doc.get("title", "")),
        abstract_text,
        reviews_summary,
        str(doc.get("word_count", "")),
        str(doc.get("last_modified_at", "")),
    ])
    content_fingerprint = sha256_text(fingerprint_text)
    priority_score = to_int(doc.get("view_count", 0)) + review_count * 10 + int(avg_rating * 10)

    abstract_embedding_id = f"emb-{doc_id}-abstract"
    nodes_embeddings.append({
        "embedding_id": abstract_embedding_id,
        "doc_id": doc_id,
        "content_type": "abstract",
        "source_text": abstract_text,
        "source_text_hash": sha256_text(abstract_text),
        "embedding_model": EMBED_MODEL,
        "embedding_version": EMBED_VERSION,
        "embedding_updated_at": EMBEDDING_UPDATED_AT,
        "content_fingerprint": content_fingerprint,
        "dirty_reason": "initial_load",
        "priority_score": priority_score,
        "review_count": review_count,
        "avg_rating": avg_rating,
    })
    nodes_embeddings_vectors.append({
        "embedding_id": abstract_embedding_id,
        "doc_id": doc_id,
        "content_type": "abstract",
        "vector_store": "pending",
        "vector_id": "",
        "vector_dims": "",
        "vector_status": "pending",
        "vector_generated_at": "",
        "vector_values": "",
    })
    edges_document_embeddings.append({"doc_id": doc_id, "embedding_id": abstract_embedding_id})
    edges_embedding_vectors.append({"embedding_id": abstract_embedding_id})

    if reviews_summary:
        reviews_embedding_id = f"emb-{doc_id}-reviews_summary"
        nodes_embeddings.append({
            "embedding_id": reviews_embedding_id,
            "doc_id": doc_id,
            "content_type": "reviews_summary",
            "source_text": reviews_summary,
            "source_text_hash": sha256_text(reviews_summary),
            "embedding_model": EMBED_MODEL,
            "embedding_version": EMBED_VERSION,
            "embedding_updated_at": EMBEDDING_UPDATED_AT,
            "content_fingerprint": content_fingerprint,
            "dirty_reason": "initial_load",
            "priority_score": priority_score,
            "review_count": review_count,
            "avg_rating": avg_rating,
        })
        nodes_embeddings_vectors.append({
            "embedding_id": reviews_embedding_id,
            "doc_id": doc_id,
            "content_type": "reviews_summary",
            "vector_store": "pending",
            "vector_id": "",
            "vector_dims": "",
            "vector_status": "pending",
            "vector_generated_at": "",
            "vector_values": "",
        })
        edges_document_embeddings.append({"doc_id": doc_id, "embedding_id": reviews_embedding_id})
        edges_embedding_vectors.append({"embedding_id": reviews_embedding_id})

    # Collection node + membership edge
    file_type = str(doc.get("file_type", "UNKNOWN")).upper()
    created_at = str(doc.get("created_at", ""))
    year = created_at[:4] if len(created_at) >= 4 else "NA"
    collection_ref = doc.get("collection") or {}
    collection_id = collection_ref.get("collection_id") or f"COLL_{file_type}_{year}"
    collection_name = collection_ref.get("collection_name") or f"{file_type} {year}"
    if collection_id not in nodes_collections:
        nodes_collections[collection_id] = {
            "collection_id": collection_id,
            "collection_name": collection_name,
            "source_type": file_type.lower(),
            "ingestion_batch": INGESTION_BATCH,
            "refresh_policy": "incremental_on_change_or_demand",
            "active": "true",
        }
    elif nodes_collections[collection_id]["source_type"] != file_type.lower():
        nodes_collections[collection_id]["source_type"] = "mixed"
    edges_in_collection.append({
        "doc_id": doc_id,
        "collection_id": collection_id,
        "file_name": doc.get("file_name", ""),
        "file_type": file_type,
        "created_at": created_at,
        "last_modified_at": doc.get("last_modified_at", ""),
    })


for override in access_overrides:
    edges_access_overrides.append({k: override.get(k, "") for k in ACCESS_OVERRIDE_FIELDS})


# --- Exportar ---
print("Exportando nodos:")
save_csv(f"{OUTPUT_DIR}/nodes_documents.csv",  nodes_documents,               DOC_FIELDS)
save_csv(f"{OUTPUT_DIR}/nodes_persons.csv",    list(nodes_persons.values()),  ["person_id", "name", "email", "role", "organization_area", "organization_unit", "organization_subunit"])
save_csv(f"{OUTPUT_DIR}/nodes_topics.csv",     list(nodes_topics.values()),   ["topic_id", "topic_name", "topic_slug"])
save_csv(f"{OUTPUT_DIR}/nodes_domains.csv",    list(nodes_domains.values()),  ["domain_id", "domain_name"])
save_csv(f"{OUTPUT_DIR}/nodes_departments.csv", list(nodes_departments.values()), ["dept_id", "dept_name"])
save_csv(f"{OUTPUT_DIR}/nodes_reviews.csv",    nodes_reviews,                 REVIEW_FIELDS)
save_csv(f"{OUTPUT_DIR}/nodes_review_summaries.csv", nodes_review_summaries,   REVIEW_SUMMARY_FIELDS)
save_csv(f"{OUTPUT_DIR}/nodes_review_topics.csv", list(nodes_review_topics.values()), REVIEW_TOPIC_FIELDS)
save_csv(f"{OUTPUT_DIR}/nodes_embeddings.csv", nodes_embeddings,               EMBED_FIELDS)
save_csv(f"{OUTPUT_DIR}/nodes_collections.csv",list(nodes_collections.values()), COLLECTION_FIELDS)
save_csv(f"{OUTPUT_DIR}/nodes_embeddings_vectors.csv", nodes_embeddings_vectors, VECTOR_FIELDS)

print("Exportando edges:")
save_csv(f"{OUTPUT_DIR}/edges_owned_by.csv",          edges_owned_by,         ["doc_id", "person_id"])
save_csv(f"{OUTPUT_DIR}/edges_authored_by.csv",       edges_authored_by,      ["doc_id", "person_id"])
save_csv(f"{OUTPUT_DIR}/edges_has_access.csv",        edges_has_access,       ["person_id", "doc_id", "access_level"])
save_csv(f"{OUTPUT_DIR}/edges_review_written_by.csv", edges_review_written_by, REVIEW_WRITTEN_BY_FIELDS)
save_csv(f"{OUTPUT_DIR}/edges_reviewed_document.csv", edges_reviewed_document, REVIEWED_DOCUMENT_FIELDS)
save_csv(f"{OUTPUT_DIR}/edges_review_votes.csv",      list(edges_review_votes_by_key.values()), REVIEW_VOTE_FIELDS)
save_csv(f"{OUTPUT_DIR}/edges_review_summary_document.csv", edges_review_summary_document, REVIEW_SUMMARY_DOCUMENT_FIELDS)
save_csv(f"{OUTPUT_DIR}/edges_review_mentions_topic.csv", edges_review_mentions_topic, REVIEW_MENTIONS_TOPIC_FIELDS)
save_csv(f"{OUTPUT_DIR}/edges_document_embeddings.csv", edges_document_embeddings, DOCUMENT_EMBEDDING_FIELDS)
save_csv(f"{OUTPUT_DIR}/edges_embedding_vectors.csv", edges_embedding_vectors, EMBEDDING_VECTOR_FIELDS)
save_csv(f"{OUTPUT_DIR}/edges_in_collection.csv",     edges_in_collection,    IN_COLLECTION_FIELDS)
save_csv(f"{OUTPUT_DIR}/edges_has_topic.csv",         edges_has_topic,        ["doc_id", "topic_id"])
save_csv(f"{OUTPUT_DIR}/edges_belongs_to_domain.csv", edges_belongs_to_domain, ["doc_id", "domain_id"])
save_csv(f"{OUTPUT_DIR}/edges_belongs_to_dept.csv",   edges_belongs_to_dept,   ["doc_id", "dept_id"])
save_csv(f"{OUTPUT_DIR}/edges_references.csv",          edges_references,        ["from_doc_id", "to_doc_id"])
save_csv(f"{OUTPUT_DIR}/edges_previous_version.csv",    edges_previous_version,  ["new_doc_id", "old_doc_id"])
save_csv(f"{OUTPUT_DIR}/edges_accessible_by_org.csv",   edges_accessible_by_org, ["doc_id", "org_id", "org_level", "policy"])
save_csv(f"{OUTPUT_DIR}/edges_access_overrides.csv",    edges_access_overrides,  ACCESS_OVERRIDE_FIELDS)

print(f"\n✓ {len(nodes_documents)} documentos | {len(nodes_persons)} personas | "
    f"{len(nodes_topics)} topics | {len(nodes_domains)} dominios | "
    f"{len(nodes_reviews)} reviews | {len(nodes_review_topics)} review topics | "
    f"{len(nodes_embeddings)} embeddings | {len(nodes_collections)} collections | "
    f"{len(nodes_embeddings_vectors)} vector rows")
