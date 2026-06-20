# Bindex

Bindex es una capa metadata-first para gobernanza documental y recuperación inteligente con GraphRAG. No reemplaza los repositorios fuente ni duplica archivos: organiza metadatos, relaciones, permisos, reviews, colecciones y señales semánticas para responder búsquedas de forma segura, auditable y útil para operación.

## Documentos de Pitch

- [ABSTRACT_BUSINESS.md](ABSTRACT_BUSINESS.md): narrativa para stakeholders de negocio, auditoría, seguridad y cumplimiento.
- [ABSTRACT_TECH.md](ABSTRACT_TECH.md): narrativa técnica sobre GraphRAG, modelo de datos, reviews auditables, colecciones normalizadas y embeddings desacoplados.

## Idea Central

Bindex combina dos señales:

- **Grafo determinístico:** permisos, ownership, sensibilidad, colecciones, versiones, referencias, reviews y trazabilidad.
- **Señal semántica:** resúmenes, reviews, votos de utilidad y embeddings para interpretar intención de búsqueda.

El resultado es una base confiable para localizar documentos, respetar controles de acceso, demostrar cumplimiento y preparar explotación segura con IA.

El modelo de seguridad aplica precedencia deny-first: un bloqueo organizacional supera permisos individuales ordinarios, salvo overrides temporales, aprobados y auditables para investigación, auditoría o continuidad operativa.
