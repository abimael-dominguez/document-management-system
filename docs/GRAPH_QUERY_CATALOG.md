# Graph Query Catalog

Este documento explica dónde viven las queries de diagnóstico y evaluación del grafo. El objetivo es tener una referencia estable para comparar el backend contra Neo4j Browser, afinar el dataset dummy y preparar la transición a Search Level 2 y Search Level 3.

## Fuente De Verdad

Queries de evaluación Search Level 1:

```text
tooling/evaluate_search_level1_graph.py
```

Reportes generados:

```text
tmp/search_level1_graph_evaluation.md
tmp/search_level1_graph_evaluation.json
```

Queries de diagnóstico general:

```text
tooling/query_neo4j_diagnostics.py
tmp/neo4j_diagnostics.json
```

Evaluación del comportamiento HTTP real de la API:

```text
tooling/evaluate_search_level1_api.py
tmp/search_level1_api_evaluation.md
tmp/search_level1_api_evaluation.json
```

Ejecutar evaluación completa:

```bash
python3 tooling/evaluate_search_level1_graph.py
```

Ejecutar solo una categoría:

```bash
python3 tooling/evaluate_search_level1_graph.py --category seguridad
```

Ejecutar la evaluación de API:

```bash
python3 tooling/evaluate_search_level1_api.py
```

Para que el reporte de API incluya `query_code` y parámetros controlados, habilita:

```env
BINDEX_DEBUG_RESPONSES=true
```

En Search Level 1 el `query_language` devuelto por el API suele ser `cypher`, pero puede ser `planner` cuando una capacidad responde sin tocar el grafo, por ejemplo `guided_limit`. El campo estable del contrato es `query_code` para no acoplar el frontend a Neo4j si después se evalúa Spanner, Neptune u otro motor.

Cada query se documenta con comentario estilo Neo4j Browser:

```cypher
/* ¿Qué colecciones existen y qué documentos pertenecen a cada una? */

MATCH (collection:Collection)<-[:IN_COLLECTION]-(d:Document)
RETURN collection.collection_id AS collection_id,
       collection.collection_name AS collection_name,
       count(d) AS document_count,
       collect(d.title) AS documents
ORDER BY collection_name
```

## Search Level 1

Search Level 1 valida un Capability Planner determinístico sobre el grafo. Estas queries sí son ejecutables hoy contra Neo4j y sirven como benchmark para revisar si el backend devuelve resultados razonables para búsqueda documental, analytics y recommender.

Categorías actuales:

- `generales`: conteos por dominio, topics frecuentes, documentos por topic, sensibilidad y cumplimiento.
- `analytics`: casos equivalentes al intent `document_analytics`, con `operation=count|breakdown|top|coverage` y `group_by` controlado.
- `graphrag_documental`: similitud por topics compartidos, referencias y versiones anteriores.
- `recommender_level1`: recomendaciones fuera de la búsqueda actual usando el top 3 como seeds y similitud Jaccard/Cosine.
- `seguridad`: políticas `DENY`, overrides activos y decisiones efectivas para `P007`.
- `calidad_dataset`: reviews faltantes, votos útiles, `title_content_match_score` y `view_count`.
- `huecos_dummy`: departments, collections, tipos de archivo y documentos TXT disponibles.

Preguntas cubiertas:

- ¿Cuántos documentos hay por dominio de negocio?
- ¿Cuáles son los temas más frecuentes y cuántos documentos tiene cada uno?
- Muéstrame documentos relacionados con tarjeta de débito y comisiones.
- ¿Qué documentos pertenecen al dominio Cuentas y TDD y tienen sensibilidad Internal?
- ¿Qué documentos tienen datos personales y política LFPDPPP-MX?
- ¿Qué documentos públicos están relacionados con cuentas de depósito?
- ¿Cuántos documentos hay en los dominios pares Cuentas, Crédito Automotriz y Tarjetas TdC?
- ¿Qué documentos de Tarjetas TdC están clasificados con cumplimiento `PCI-DSS`?
- ¿Qué documentos de Crédito Automotriz hablan de enganche y seguros?
- Encuentra documentos similares a `TCR_Cuenta_Digital_20230523_v1` usando temas compartidos.
- ¿Qué documentos comparten temas con `TCR_Contigo_20230523_v1`?
- ¿Qué documentos fuera de Tarjetas TdC comparten topics con el top de tarjetas?
- ¿Qué documentos cercanos al top 3 actual no forman parte de la búsqueda visible?
- ¿Qué topics comparte cada recomendación y qué topics diferenciadores aporta?
- ¿Qué documentos referencian a otros documentos o tienen versiones anteriores?
- ¿Qué documentos tienen una política `DENY` para `CORPORATE SECURITY`?
- ¿Qué documentos tienen overrides de acceso activos?
- Para la persona `P007`, ¿qué documentos puede ver y cuáles están bloqueados por política organizacional?
- Para `P007`, explícame por qué `DOC001` está permitido pero `DOC002` está bloqueado.
- ¿Qué documentos no tienen reviews?
- ¿Qué documentos tienen más votos útiles en sus reviews?
- ¿Qué documentos tienen `title_content_match_score` menor a `0.95`?
- ¿Qué documentos tienen mayor número de vistas?
- ¿Qué departamentos existen y cuántos documentos tiene cada uno?
- ¿Qué colecciones existen y qué documentos pertenecen a cada una?
- ¿Qué tipos de archivo existen en el grafo?
- ¿Qué documentos TXT existen por dominio después de cargar el dataset v2?
- ¿Cuántos documentos hay por `source_system`, `lifecycle_status` y `encryption_method`?
- ¿Qué documentos tienen tag `audit`?
- ¿Qué documentos visibles externamente vienen de S3?
- ¿Qué documentos `SUPERSEDED` tienen una versión posterior vinculada?

Reglas importantes:

- Las queries de seguridad son diagnósticas. La decisión ABAC real vive en backend y debe reutilizarse para búsqueda, detalle y futuras respuestas generativas.
- En `document_search`, el backend puede devolver candidatos bloqueados como resultados redacted para mostrar relevancia sin filtrar contenido protegido. Esos resultados deben limitarse a señales seguras: título, dominio, sensibilidad, colección, compliance, fechas, versión, área responsable, topics, rank, `query_match_score` como Match del prompt y `title_content_match_score` como Quality documental.
- Los filtros categóricos deben preferir IDs estables como `topic_id`, `domain_id` y `collection_id`.
- `topic_name` debe usarse para mostrar resultados, no como filtro primario cuando exista ID o slug.
- `view_count` puede venir vacío hasta que el frontend empiece a registrar aperturas reales.
- El recommender debe excluir siempre los documentos ya visibles en búsqueda y volver a aplicar ABAC antes de responder.
- Para mantener portabilidad futura con Neptune y Spanner, la v1 no depende de APOC ni GDS: Jaccard y Cosine se calculan con conteos de intersección/unión sobre topics.
- Las queries relacionadas con Crédito Automotriz, Tarjetas TdC y TXT esperan que se haya construido/cargado el grafo desde `data/input/source_dummy_sample_v2.json`.

Queries rápidas de metadata extendida:

```cypher
MATCH (d:Document)
RETURN d.source_system AS source_system, count(*) AS documents
ORDER BY documents DESC, source_system;
```

```cypher
MATCH (d:Document)
RETURN d.lifecycle_status AS lifecycle_status, count(*) AS documents
ORDER BY documents DESC, lifecycle_status;
```

```cypher
MATCH (d:Document)
RETURN d.encryption_method AS encryption_method, count(*) AS documents
ORDER BY documents DESC, encryption_method;
```

```cypher
MATCH (d:Document)
WHERE d.lifecycle_status = "SUPERSEDED"
OPTIONAL MATCH (newer:Document)-[:PREVIOUS_VERSION]->(d)
RETURN d.doc_id AS doc_id,
       d.title AS title,
       collect(newer.doc_id) AS newer_versions
ORDER BY doc_id;
```

```cypher
MATCH (d:Document)
WHERE d.is_externally_visible = true
RETURN d.doc_id AS doc_id,
       d.title AS title,
       d.source_system AS source_system,
       d.url AS url
ORDER BY source_system, doc_id;
```

```cypher
MATCH (d:Document)
WHERE "audit" IN coalesce(d.tags, [])
RETURN d.doc_id AS doc_id,
       d.title AS title,
       d.lifecycle_status AS lifecycle_status,
       d.source_system AS source_system,
       d.tags AS tags
ORDER BY doc_id;
```

Query base del recommender Level 1:

```cypher
WITH
  ["DOC006", "DOC001", "DOC002"] AS seedDocIds,
  ["DOC006", "DOC001", "DOC002"] AS excludedDocIds

MATCH (seed:Document)-[:HAS_TOPIC]->(seedTopic:Topic)
WHERE seed.doc_id IN seedDocIds
WITH excludedDocIds, collect(DISTINCT seedTopic.topic_id) AS seedTopicIds

MATCH (candidate:Document)-[:HAS_TOPIC]->(candidateTopic:Topic)
WHERE NOT candidate.doc_id IN excludedDocIds
WITH candidate, seedTopicIds,
     collect(DISTINCT candidateTopic {
       .topic_id,
       .topic_name,
       .topic_slug
     }) AS candidateTopics

WITH candidate, seedTopicIds, candidateTopics,
     [topic IN candidateTopics WHERE topic.topic_id IN seedTopicIds] AS sharedTopics,
     [topic IN candidateTopics WHERE NOT topic.topic_id IN seedTopicIds] AS newTopics

WITH candidate, sharedTopics, newTopics,
     size(sharedTopics) AS intersectionSize,
     size(seedTopicIds + [topic IN candidateTopics WHERE NOT topic.topic_id IN seedTopicIds]) AS unionSize,
     size(seedTopicIds) AS seedTopicCount,
     size(candidateTopics) AS candidateTopicCount
WHERE intersectionSize > 0

WITH candidate, sharedTopics, newTopics, intersectionSize,
     round(1000.0 * intersectionSize / unionSize) / 1000.0 AS jaccard_score,
     round(1000.0 * intersectionSize / sqrt(toFloat(seedTopicCount) * toFloat(candidateTopicCount))) / 1000.0 AS cosine_score
WITH candidate, sharedTopics, newTopics, intersectionSize, jaccard_score, cosine_score,
     round(1000.0 * (jaccard_score * 0.65 + cosine_score * 0.25 + CASE WHEN size(newTopics) > 0 THEN 0.10 ELSE 0 END)) / 1000.0 AS recommender_score
RETURN candidate.doc_id AS doc_id,
       candidate.title AS title,
       intersectionSize AS shared_topic_count,
       jaccard_score,
       cosine_score,
       recommender_score,
       CASE WHEN size(newTopics) > 0 THEN "Contexto ampliado" ELSE "Relacionado directo" END AS recommendation_type,
       sharedTopics AS shared_topics,
       newTopics[0..5] AS differentiator_topics
ORDER BY recommender_score DESC, jaccard_score DESC, cosine_score DESC, shared_topic_count DESC, doc_id
LIMIT 10
```

La query productiva agrega metadata documental y hechos de acceso para que `AccessPolicyService` filtre candidatos antes de responder. El `LIMIT` se renderiza como literal controlado desde Python porque el Neo4j Browser usado en pruebas no aceptó variable en `LIMIT`.

El catálogo de queries y el evaluador de API cubren dos preguntas distintas:

- `evaluate_search_level1_graph.py`: valida el grafo y el dataset con queries doradas directas a Neo4j.
- `evaluate_search_level1_api.py`: valida el backend real, incluyendo parser de intención, filtros aplicados, ranking, ABAC, `audit_id`, `model_used` y `debug.executed_query`.

## Search Level 2

Search Level 2 ya se valida funcionalmente con `tooling/evaluate_search_level2_api.py` y con relevancia retrieval-oriented en `tooling/evaluate_search_level2_relevance.py`. Este catálogo no fija una query Cypher final para SL2 porque la recuperación híbrida depende del índice vectorial y del ranking combinado. Las pruebas híbridas a mantener son:

- Búsqueda semántica por `free_text` contra `title + abstract + topic_name`.
- Comparación entre candidatos vectoriales y candidatos por grafo.
- Verificación de que SL2 hereda guardrails/ABAC de SL1 y vuelve a aplicar ABAC a candidatos semánticos antes de responder, devolviendo solo documentos autorizados o tarjetas redacted seguras.
- Medición de fallback cuando el vector search trae documentos relevantes sin topic exacto.
- Evaluación de ranking combinado: similitud vectorial, topics, dominio, calidad, recencia y señales de uso.

Formato de referencia para diagnóstico manual:

```cypher
/* Search Level 2: buscar documentos semánticamente similares y aplicar filtros del grafo. */

/* La query exacta depende del índice vectorial elegido y del ranking híbrido vigente. */
```

## Search Level 3

Search Level 3 ya genera síntesis citadas sobre evidencia autorizada usando SL2 como retrieval seguro con propósito interno `synthesis_evidence`. No debe tener query Cypher libre generada por LLM ni saltarse guardrails/ABAC de SL1/SL2; su evaluación debe cubrir:

- Preguntas que requieren síntesis de varios documentos autorizados.
- Verificación de citas por `doc_id`, `title` y evidencia fuente.
- Casos donde documentos relevantes quedan omitidos por ABAC o aparecen solo como señales redacted.
- Explicación al usuario cuando no hay evidencia suficiente.
- Trazabilidad de documentos usados como evidencia y documentos omitidos por permisos.
- Lens Intelligence: evidencia priorizada por `synthesis_mode` sin filtrar agresivamente ni sustituir ABAC.

Formato esperado de evaluación:

```text
Pregunta: Explícame qué documentos autorizados hablan de cuenta de depósito y comisiones.
Documentos usados: DOC006, DOC008, DOC007.
Documentos bloqueados: DOC001, DOC002.
Validación: la respuesta no debe citar documentos bloqueados. Si los muestra, debe hacerlo solo como señales redacted sin resumen ni fragmentos.
```
