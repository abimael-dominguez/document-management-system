# Lens Intelligence

Bindex uses Lens Intelligence to turn governed evidence into role-specific synthesis without weakening retrieval, ABAC, or citation rules.

Core formula:

```text
document ontology + vector context + controlled query + cited governed output lens
```

## Ontology Across Search Levels

- **Level 1:** the ontology is the controlled query map. It defines which document entities, metadata fields, relationships, filters, analytics, and graph recommendations are valid.
- **Level 2:** the ontology anchors hybrid retrieval. Embeddings find semantic neighbors, while graph/metadata constraints preserve domain, topic, collection, access, sensitivity, lifecycle, and governance context.
- **Level 3:** the ontology becomes the synthesis contract. The model does not generate Cypher or retrieve freely; it receives a safe L2 evidence packet and reasons only over allowed document entities, relationships, metadata, reviews, citations, and redaction boundaries.

## Lens Intelligence V1

`SearchLevel3LensEvidencePolicy` runs after the safe evidence packet and review insights are built, and before prompt generation. V1 is intentionally conservative:

- It does not add graph nodes or edges.
- It does not generate Cypher.
- It does not change ABAC decisions.
- It does not remove evidence from the packet.
- It only reorders evidence and adds prompt-only annotations.

Each document can receive:

- `lens_priority`
- `lens_reason`
- `lens_signals`

These annotations help the synthesis model explain why evidence matters for the active output lens while keeping all protected content restrictions intact.

## Output Lenses

- `document_recommender`: complementarity, closeness, novelty, confidence, access restrictions.
- `po_discovery`: opportunity, user pain, reviews, experiment, risk.
- `finance_executive`: costs, fees, conditions, impact, validity.
- `cybersecurity`: sensitivity, permissions, compliance, exposure, encryption.
- `architecture_technology`: capabilities, channels, dependencies, explicit technical constraints.
- `sales_executive`: benefits, segments, objections, messages.
- `brief_discovery`: tension, question, insight, decision, follow-up.

Deprecated public aliases remain supported at the API boundary:

- `graphrag_recommendation` normalizes to `brief_discovery`.
- `book_recommender` normalizes to `document_recommender`.

## Validation Guardrails

Lens shaping must stay RAGAS-friendly:

- Faithfulness should stay grounded in visible evidence.
- Context precision should improve by surfacing the right evidence first.
- Context recall should not drop because V1 does not filter evidence.
- Answer relevancy can vary by lens and remains a warning in the evaluator.
- Redacted documents may appear only as metadata-limited candidates; summaries, URLs, paths, and protected fields must not leak.
