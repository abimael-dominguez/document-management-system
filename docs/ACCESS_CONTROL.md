# Control de Acceso en Bindex

Bindex aplica un modelo de control de acceso híbrido para documentos distribuidos. Combina permisos individuales, políticas organizacionales ABAC y overrides excepcionales con caducidad y trazabilidad.

## Objetivo

El objetivo del modelo es asegurar que una búsqueda GraphRAG solo exponga contenido documental que el usuario puede consultar bajo reglas explícitas de seguridad, sensibilidad y cumplimiento. Los documentos sin permiso pueden aparecer únicamente como señales de descubrimiento redacted cuando el prompt lo permite; nunca aportan resumen, URL, ruta, autores, owners, reviews completas ni metadata protegida.

Bindex no debe usar la señal semántica para saltarse reglas de acceso. El grafo determinístico y el resolver ABAC son la fuente de verdad; la semántica puede recuperar o priorizar candidatos, pero la respuesta final siempre queda limitada a documentos autorizados o tarjetas redacted seguras.

## Capas de Acceso

### Acceso Individual

Archivo:

```text
data/output/edges_has_access.csv
```

Relación:

```text
(Person)-[:HAS_ACCESS {access_level}]->(Document)
```

Uso:

- permisos explícitos por persona
- colaboración documental normal
- owners, lectores, editores, revisores o administradores

Ejemplos de `access_level`:

```text
READ
COMMENT
WRITE
REVIEW
PUBLISH
OWNER
ADMIN
NO_ACCESS
TEMP_ACCESS
```

Los valores permitidos se documentan en:

```text
data/input/catalogs/catalog_access_levels.json
```

### ABAC Organizacional

Archivo:

```text
data/output/edges_accessible_by_org.csv
```

Relación conceptual:

```text
(Document)-[:ORG_ACCESS_POLICY {org_level, policy}]->(Organization)
```

Uso:

- permitir o bloquear acceso por área, unidad o subunidad
- aplicar restricciones por sensibilidad, incidente o segregación de funciones
- evitar listar persona por persona cuando la regla es organizacional

Campos:

```text
doc_id
org_id
org_level
policy
```

Valores de `org_level`:

```text
area
unit
subunit
```

Valores de `policy`:

```text
ALLOW
DENY
```

### Overrides Excepcionales

Archivo:

```text
data/output/edges_access_overrides.csv
```

Relación:

```text
(Person)-[:ACCESS_OVERRIDE]->(Document)
```

Uso:

- emergencia operativa
- auditoría
- investigación de seguridad
- legal hold
- revisión de cumplimiento

Un override no es un permiso ordinario. Es una excepción temporal que debe tener motivo, aprobación, vigencia y auditoría reforzada.

Campos:

```text
override_id
person_id
doc_id
override_type
access_level
reason
approved_by
valid_from
valid_until
active
```

Los tipos permitidos viven en:

```text
data/input/catalogs/catalog_access_override_types.json
```

Tipos actuales:

```text
BREAK_GLASS
AUDIT
LEGAL_HOLD
SECURITY_INVESTIGATION
COMPLIANCE_REVIEW
JUSTIFIED_ACCESS_REQUEST
```

### Solicitudes Temporales de Acceso

Bindex tambien soporta una solicitud de permiso desde una tarjeta `BLOCKED`.
El usuario no obtiene resumen, URL, ruta, owners, autores, reviews ni metadata extra
mientras el documento siga bloqueado; solo puede ver metadata de descubrimiento
autorizada y enviar una justificacion.

Endpoint:

```text
POST /documents/{doc_id}/access-requests
```

Body:

```json
{
  "reason": "Necesito validar comisiones para una propuesta comercial.",
  "duration_hours": 24,
  "requested_access_level": "READ",
  "override_type": "JUSTIFIED_ACCESS_REQUEST"
}
```

La implementacion actual de demo autoaprueba la solicitud con
`approval_mode=DEMO_AUTO_APPROVED` para que el flujo sea demostrable end-to-end.
Al aprobarse, Bindex crea:

```text
(Person)-[:REQUESTED_ACCESS]->(AccessRequest)
(AccessRequest)-[:REQUESTS_ACCESS_TO]->(Document)
(Person)-[:ACCESS_OVERRIDE]->(Document)
```

Modelo `AccessRequest`:

```text
request_id
person_id
doc_id
status
requested_access_level
override_type
reason
duration_hours
created_at
decided_at
approved_by
valid_from
valid_until
override_id
audit_id
approval_mode
message
```

El override resultante es temporal, justificado y auditado. La misma regla ABAC
lo acepta solo si `active=true`, tiene `reason`, `approved_by`,
`valid_from` y `valid_until`, y la fecha actual esta dentro de la ventana.
Cuando expira `valid_until`, deja de otorgar acceso aunque la relacion siga en
Neo4j.

Catalogos relacionados:

```text
data/input/catalogs/catalog_access_override_types.json
data/input/catalogs/catalog_access_request_statuses.json
data/input/catalogs/catalog_access_request_duration_presets.json
```

Para produccion, el contrato puede conservarse y cambiar el estado inicial a
`PENDING`, integrando aprobacion humana, reglas de riesgo o ITSM antes de crear
el `ACCESS_OVERRIDE`.

## Precedencia Deny-First

La aplicación debe evaluar acceso en este orden:

1. Si existe un override activo, aprobado, vigente y justificado: permitir según `access_level` y registrar auditoría reforzada.
2. Si el documento tiene `DENY` para la subunidad del usuario: denegar.
3. Si el documento tiene `DENY` para la unidad del usuario: denegar.
4. Si el documento tiene `DENY` para el área del usuario: denegar.
5. Si existe acceso individual explícito en `edges_has_access.csv`: permitir según `access_level`.
6. Si el documento tiene `ALLOW` para algún nivel organizacional del usuario: permitir `READ`.
7. Si no hay regla explícita: resolver con `sensitivity_level`, ownership y defaults de la aplicación.

Regla clave:

```text
DENY organizacional > acceso individual ordinario
```

Excepción controlada:

```text
override activo y aprobado > DENY organizacional
```

## Reglas de Validación

Un override válido debe cumplir:

- `override_id` único
- `person_id` existente en `nodes_persons.csv`
- `doc_id` existente en `nodes_documents.csv`
- `approved_by` existente en `nodes_persons.csv`
- `override_type` existente y habilitado en `catalog_access_override_types.json`
- `access_level` existente en `catalog_access_levels.json`
- `reason` no vacío
- `valid_from` y `valid_until` en formato ISO 8601
- `valid_until` obligatorio
- `active=true` solo dentro de ventana temporal vigente

## Auditoría Esperada

Cada uso de un override debe generar un evento de auditoría en la aplicación futura con, al menos:

```text
event_id
timestamp
person_id
doc_id
override_id
action
request_context
decision
reason
approved_by
valid_until
approval_mode
```

Esto permite demostrar por qué un usuario accedió a un documento aun cuando existía una restricción organizacional.

## Casos de Prueba

Los tests iniciales están en:

```text
tests/unit/domain/test_access_policy_service.py
```

Cubren:

- `DENY` organizacional gana sobre acceso individual.
- override activo y aprobado gana sobre `DENY` organizacional.
- override expirado no gana sobre `DENY` organizacional.

Ejecución:

```bash
python3 -m unittest tests.unit.domain.test_access_policy_service
```

## Implicación para GraphRAG

El flujo de recuperación debe ser:

1. Identificar usuario y atributos organizacionales.
2. Ejecutar retrieval controlado con filtros de grafo y señales semánticas cuando aplique.
3. Aplicar reglas de acceso determinísticas a cada candidato antes de responder.
4. Entregar documentos autorizados completos o tarjetas `BLOCKED` redacted con metadata segura.
5. Para síntesis generativa, construir evidencia solo con documentos visibles; los bloqueados pueden figurar únicamente como omitidos por permisos.
6. Registrar consulta, filtros aplicados, documentos excluidos/redactados y decisión de acceso.

Esto evita que embeddings, similitud semántica o expansión de consulta expongan contenido protegido de documentos bloqueados.
