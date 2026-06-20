# Bindex

Bindex es un gestor documental distribuido que optimiza la recuperación de información mediante **GraphRAG** y habilita la gobernanza integral de datos no estructurados, con un enfoque nativo en ciberseguridad y cumplimiento normativo.

Su diseño es **metadata-first**: Bindex no es un almacén de datos (data warehouse) ni reemplaza los repositorios fuente, sino que opera como una capa agnóstica de organización, trazabilidad y recuperación inteligente sobre documentos distribuidos.

## ⚠️ Problema que Resuelve
La **dispersión documental** es el problema central en las organizaciones: la información crítica vive fragmentada en múltiples silos aislados. Esto genera:
* Duplicidades operativas e inconsistencia de datos.
* Demoras críticas en la localización de información.
* Riesgos elevados de exposición de datos.
* Complejidad extrema para realizar auditorías efectivas.

## 💡 Propuesta de Valor
Bindex trasciende la función de un buscador tradicional; es una herramienta de gobernanza operativa del conocimiento que integra:
* **Localización transversal** de documentos indexados en entornos híbridos.
* **Respeto estricto de permisos** y niveles de sensibilidad en tiempo de ejecución.
* **Trazabilidad granular** de accesos, consultas y uso.
* **Reducción drástica** de los tiempos de búsqueda e indexación.
* **Soporte nativo** a los equipos de seguridad, auditoría y cumplimiento (*compliance*).
* **Base de conocimiento confiable** y limpia para la explotación de datos mediante Inteligencia Artificial (LLMs).

## 🏗️ Arquitectura de Recuperación (GraphRAG)
Bindex extrae y normaliza metadatos técnicos, de negocio y de lenguaje natural para transformarlos en una estructura de **Grafo de Conocimiento**:
* **Nodos:** Entidades del ecosistema (`documentos`, `personas`, `reviews`, `dominios`, `temas`, `colecciones`, `embeddings`).
* **Bordes (Edges):** Relaciones lógicas y operativas (`propiedad`, `acceso`, `reviews`, `votos`, `pertenencia a colecciones`, `referencias`, `versionado`, `relaciones operativas`).

### Modelo de Recuperación Híbrido
El motor de búsqueda combina dos señales complementarias para resolver consultas:
1. **Grafo Determinístico:** Validación en tiempo de ejecución de relaciones explícitas entre documentos, control de accesos avanzado (**RBAC/ABAC**), niveles de sensibilidad, control de versiones, ownership y trazabilidad.
2. **Señal Semántica:** Captura del contexto de lenguaje natural a partir de resúmenes, *reviews* y señales de utilidad tipo upvote/downvote para interpretar la verdadera intención de búsqueda.

> **Flujo de ejecución:** El pipeline de recuperación estructura el espacio de respuesta con reglas duras del grafo determinístico, aplica ABAC antes de exponer contenido y después prioriza candidatos válidos mediante análisis semántico. Los documentos sin permiso solo pueden mostrarse como discovery redacted con metadata mínima, nunca como evidencia con contenido protegido. El resultado es una búsqueda más precisa, auditable y útil para la operación diaria.

### Modelo de Datos Actual
El modelo separa entidades de primer nivel para evitar duplicidad y facilitar auditoría:
* **Review como nodo auditable:** `(Person)-[:WROTE_REVIEW]->(Review)-[:REVIEWS]->(Document)`.
* **Votos sobre reviews:** `(Person)-[:VOTED_ON]->(Review)`, con una relación única por persona y review para evitar votos duplicados.
* **Colecciones normalizadas:** `Collection` es un nodo único y la pertenencia documental se representa como `(Document)-[:IN_COLLECTION]->(Collection)`.
* **Acceso excepcional controlado:** `edges_access_overrides.csv` modela overrides temporales y auditables para casos de emergencia, auditoría, investigación de seguridad, legal hold o revisión de cumplimiento.
* **Embeddings desacoplados:** el manifiesto de embeddings conserva hashes, fingerprints, prioridad y estado de vectorización para conectar el grafo con un vector DB sin acoplar el runtime al CSV.

### Precedencia de Acceso
La política de acceso sigue un enfoque **deny-first**:
1. Override activo, aprobado, vigente y justificado.
2. `DENY` organizacional por subunidad, unidad o área.
3. Acceso individual explícito.
4. `ALLOW` organizacional.
5. Reglas por sensibilidad y defaults de la aplicación.

Este orden evita que permisos individuales ordinarios salten bloqueos organizacionales, pero conserva un mecanismo break-glass trazable para investigaciones y continuidad operativa.

La especificación completa del modelo RBAC/ABAC está en `docs/ACCESS_CONTROL.md`.

## 🔒 Seguridad y Cumplimiento Normativo

La dispersión documental debilita directamente la postura de seguridad de la información. Bindex mitiga este impacto fortaleciendo los siguientes vectores:

### 🛡️ Tríada CID y Trazabilidad
* **Confidencialidad:** Evita la proliferación de copias huérfanas con permisos desiguales o desactualizados.
* **Integridad:** Controla la coexistencia de versiones inconsistentes, asegurando una fuente de verdad funcional.
* **Disponibilidad:** Reduce la fricción operativa para hallar la versión correcta en el momento adecuado.
* **Trazabilidad:** Centraliza y unifica las evidencias de acceso, eliminando los logs repartidos entre múltiples plataformas.

### 📜 Garantía de Cumplimiento (Compliance)
Bindex proporciona las primitivas tecnológicas para demostrar de manera auditable que la información no estructurada de la organización:
1. Está correctamente **clasificada** bajo estándares internos.
2. Se **protege** dinámicamente según su nivel de sensibilidad.
3. Se **consulta** única y exclusivamente bajo autorización explícita.
4. Se **comparte** bajo entornos controlados y monitoreados.
5. Conserva una línea de tiempo e historial de **trazabilidad** inalterable.
6. Se **retiene y elimina** siguiendo criterios y políticas estrictamente definidas.
