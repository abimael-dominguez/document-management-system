import { motion } from "framer-motion";
import { type PointerEvent as ReactPointerEvent, type ReactNode, useEffect, useMemo, useRef, useState } from "react";

import { formatAccessDecision } from "../../domain/access";
import type { DocumentResult, SearchIntent } from "../../shared/api/types";
import { getSearchIntentTopicIds } from "../../domain/search";
import { BindexIcon, type BindexIconName } from "../../shared/ui/BindexIcon";

type GraphPreviewProps = {
  document: DocumentResult;
  documents?: DocumentResult[];
  personId: string;
  intent?: SearchIntent | null;
};

type GraphPoint = {
  x: number;
  y: number;
};

type GraphNodeTone = "document" | "selectedDocument" | "topic" | "domain" | "collection" | "sensitivity" | "access";

type GraphNodeModel = {
  id: string;
  label: string;
  title: string;
  tone: GraphNodeTone;
  icon: ReactNode;
};

type GraphEdge = {
  from: string;
  to: string;
};

type SearchGraph = {
  nodes: GraphNodeModel[];
  edges: GraphEdge[];
  positions: GraphPositions;
  sharedAttributeCount: number;
};

type GraphPositions = Record<string, GraphPoint>;

type DragState = {
  mode: "graph" | "node";
  nodeId?: string;
  startClientX: number;
  startClientY: number;
  startPositions: GraphPositions;
};

export function GraphPreview({ document, documents = [document], personId, intent }: GraphPreviewProps) {
  const activeDocuments = documents.length > 0 ? documents : [document];
  const sceneRef = useRef<HTMLDivElement | null>(null);
  const searchGraph = useMemo(
    () => buildSearchGraph(activeDocuments, document.doc_id, intent),
    [activeDocuments, document.doc_id, intent],
  );
  const [positions, setPositions] = useState<GraphPositions>(searchGraph.positions);
  const [dragState, setDragState] = useState<DragState | null>(null);

  useEffect(() => {
    setPositions(searchGraph.positions);
  }, [searchGraph.positions]);

  function startGraphDrag(event: ReactPointerEvent<HTMLDivElement>) {
    event.preventDefault();
    sceneRef.current?.setPointerCapture(event.pointerId);
    setDragState({
      mode: "graph",
      startClientX: event.clientX,
      startClientY: event.clientY,
      startPositions: positions,
    });
  }

  function startNodeDrag(nodeId: string, event: ReactPointerEvent<HTMLDivElement>) {
    event.preventDefault();
    event.stopPropagation();
    sceneRef.current?.setPointerCapture(event.pointerId);
    setDragState({
      mode: "node",
      nodeId,
      startClientX: event.clientX,
      startClientY: event.clientY,
      startPositions: positions,
    });
  }

  function handlePointerMove(event: ReactPointerEvent<HTMLDivElement>) {
    if (!dragState || !sceneRef.current) {
      return;
    }

    const rect = sceneRef.current.getBoundingClientRect();
    const deltaX = ((event.clientX - dragState.startClientX) / rect.width) * 100;
    const deltaY = ((event.clientY - dragState.startClientY) / rect.height) * 100;

    if (dragState.mode === "node" && dragState.nodeId) {
      const startPosition = dragState.startPositions[dragState.nodeId] ?? searchGraph.positions[dragState.nodeId];
      if (!startPosition) {
        return;
      }
      setPositions((current) => ({
        ...current,
        [dragState.nodeId as string]: clampNodePoint({
          x: startPosition.x + deltaX,
          y: startPosition.y + deltaY,
        }),
      }));
      return;
    }

    const panDelta = clampPanDelta(dragState.startPositions, deltaX, deltaY);
    setPositions(
      Object.fromEntries(
        Object.entries(dragState.startPositions).map(([nodeId, position]) => [
          nodeId,
          {
            x: position.x + panDelta.x,
            y: position.y + panDelta.y,
          },
        ]),
      ),
    );
  }

  function stopDrag(event: ReactPointerEvent<HTMLDivElement>) {
    if (!dragState) {
      return;
    }
    sceneRef.current?.releasePointerCapture(event.pointerId);
    setDragState(null);
  }

  const isDragging = Boolean(dragState);
  const getPosition = (nodeId: string) => positions[nodeId] ?? searchGraph.positions[nodeId] ?? { x: 50, y: 50 };

  return (
    <div className="overflow-hidden rounded-lg border border-[#0A2A57] bg-bindex-navy text-white">
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
        <div className="flex items-center gap-2 text-sm font-bold">
          <BindexIcon name="graphics" className="h-4 w-4 text-bindex-aqua" />
          Graph Insight
        </div>
        <span className="rounded-md bg-white/10 px-2 py-1 text-[11px] font-semibold text-white/70">
          search-view
        </span>
      </div>

      <div
        ref={sceneRef}
        className={`relative h-[360px] touch-none overflow-hidden ${isDragging ? "cursor-grabbing" : "cursor-grab"}`}
        onPointerDown={startGraphDrag}
        onPointerMove={handlePointerMove}
        onPointerUp={stopDrag}
        onPointerCancel={stopDrag}
      >
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_20%,rgba(45,204,205,0.16),transparent_28%),radial-gradient(circle_at_80%_40%,rgba(72,174,243,0.14),transparent_30%)]" />
        <svg className="absolute inset-0 h-full w-full" aria-hidden="true">
          {searchGraph.edges.map((edge) => (
            <GraphLine key={`${edge.from}-${edge.to}`} from={getPosition(edge.from)} to={getPosition(edge.to)} />
          ))}
        </svg>

        {searchGraph.nodes.map((node) => (
          <GraphNode
            key={node.id}
            position={getPosition(node.id)}
            tone={node.tone}
            label={node.label}
            title={node.title}
            compact={node.tone !== "document" && node.tone !== "selectedDocument"}
            onPointerDown={(event) => startNodeDrag(node.id, event)}
          >
            {node.icon}
          </GraphNode>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-3 border-t border-white/10 p-4 text-xs text-white/70">
        <span>
          Docs: <b className="text-white">{activeDocuments.length}</b>
        </span>
        <span>
          Shared attrs: <b className="text-white">{searchGraph.sharedAttributeCount}</b>
        </span>
        <span>
          Intent: <b className="text-white">{intent?.intent ?? "n/a"}</b>
        </span>
        <span>
          Persona: <b className="text-white">{personId || "n/a"}</b>
        </span>
      </div>
    </div>
  );
}

function GraphLine({ from, to }: { from: GraphPoint; to: GraphPoint }) {
  return (
    <line
      x1={`${from.x}%`}
      y1={`${from.y}%`}
      x2={`${to.x}%`}
      y2={`${to.y}%`}
      stroke="rgba(216, 226, 234, 0.45)"
      strokeWidth="1.4"
    />
  );
}

function GraphNode({
  children,
  label,
  onPointerDown,
  position,
  title,
  tone,
  compact = false,
}: {
  children: ReactNode;
  label: string;
  onPointerDown: (event: ReactPointerEvent<HTMLDivElement>) => void;
  position: GraphPoint;
  title: string;
  tone: GraphNodeTone;
  compact?: boolean;
}) {
  const toneClassName = {
    document: "border-white/70 bg-white/95 text-bindex-navy",
    selectedDocument: "border-bindex-aqua bg-bindex-aqua text-[#06202B] ring-2 ring-white/35",
    domain: "border-white bg-white text-bindex-navy",
    collection: "border-[#D6EAF8] bg-[#D6EAF8] text-bindex-navy",
    sensitivity: "border-bindex-sky bg-bindex-sky text-[#061C2F]",
    access: "border-bindex-correct/80 bg-bindex-correct text-white",
    topic: "border-bindex-aqua/80 bg-[#D8F7F7] text-bindex-navy",
  }[tone];

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.92 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.24 }}
      onPointerDown={onPointerDown}
      style={{ left: `${position.x}%`, top: `${position.y}%` }}
      className={`absolute z-10 flex -translate-x-1/2 -translate-y-1/2 select-none items-center gap-2 rounded-lg border px-3 py-2 shadow-2xl transition-shadow hover:shadow-[0_16px_36px_rgba(0,0,0,0.32)] ${
        toneClassName
      } ${
        compact ? "max-w-[150px]" : "max-w-[175px]"
      }`}
    >
      <span className="shrink-0">{children}</span>
      <span className="min-w-0">
        <span className="block text-[10px] font-black opacity-70">{label}</span>
        <span className="block truncate text-xs font-black">{title}</span>
      </span>
    </motion.div>
  );
}

function buildSearchGraph(documents: DocumentResult[], selectedDocId: string, intent?: SearchIntent | null): SearchGraph {
  const documentNodes: GraphNodeModel[] = documents.map((document) => ({
    id: documentNodeId(document.doc_id),
    label: document.doc_id,
    title: document.title,
    tone: document.doc_id === selectedDocId ? "selectedDocument" : "document",
    icon: <BindexIcon name="document" className="h-4 w-4" />,
  }));

  const attributeGroups = [
    ...sharedAttributes(
      documents,
      "topic",
      (document) => document.topics.map((topic) => ({ id: topic.topic_id, title: topic.topic_name ?? topic.topic_id })),
      getSearchIntentTopicIds(intent),
    ),
    ...sharedAttributes(documents, "domain", (document) =>
      document.domain_id ? [{ id: document.domain_id, title: document.domain_name ?? document.domain_id }] : [],
    ),
    ...sharedAttributes(documents, "collection", (document) =>
      document.collection_id
        ? [{ id: document.collection_id, title: document.collection_name ?? document.collection_id }]
        : [],
    ),
    ...sharedAttributes(documents, "sensitivity", (document) =>
      document.sensitivity_level ? [{ id: document.sensitivity_level, title: document.sensitivity_level }] : [],
    ),
    ...sharedAttributes(documents, "access", (document) => [
      { id: document.access.decision, title: formatAccessDecision(document.access.decision) },
    ]),
  ].slice(0, 11);

  const attributeNodes = attributeGroups.map((attribute) => ({
    id: attribute.nodeId,
    label: attribute.label,
    title: attribute.title,
    tone: attribute.tone,
    icon: graphAttributeIcon(attribute.tone),
  }));
  const edges = attributeGroups.flatMap((attribute) =>
    attribute.docIds.map((docId) => ({
      from: documentNodeId(docId),
      to: attribute.nodeId,
    })),
  );

  return {
    nodes: [...documentNodes, ...attributeNodes],
    edges,
    positions: buildInitialPositions(documentNodes, attributeNodes),
    sharedAttributeCount: attributeNodes.length,
  };
}

function sharedAttributes(
  documents: DocumentResult[],
  tone: Exclude<GraphNodeTone, "document" | "selectedDocument">,
  getAttributes: (document: DocumentResult) => Array<{ id: string; title: string }>,
  priorityIds: string[] = [],
) {
  const byAttribute = new Map<string, { title: string; docIds: Set<string> }>();
  for (const document of documents) {
    for (const attribute of getAttributes(document)) {
      const key = `${tone}:${attribute.id}`;
      const current = byAttribute.get(key) ?? { title: attribute.title, docIds: new Set<string>() };
      current.docIds.add(document.doc_id);
      byAttribute.set(key, current);
    }
  }

  const priorityIdSet = new Set(priorityIds);
  return [...byAttribute.entries()]
    .map(([nodeId, value]) => ({
      nodeId,
      label: attributeLabel(tone, value.docIds.size),
      title: value.title,
      tone,
      docIds: [...value.docIds],
      isPriority: priorityIdSet.has(nodeId.split(":").slice(1).join(":")),
    }))
    .filter((attribute) => documents.length === 1 || attribute.docIds.length > 1 || attribute.isPriority)
    .sort((left, right) => {
      if (left.isPriority !== right.isPriority) {
        return left.isPriority ? -1 : 1;
      }
      return right.docIds.length - left.docIds.length || left.title.localeCompare(right.title);
    });
}

function buildInitialPositions(documentNodes: GraphNodeModel[], attributeNodes: GraphNodeModel[]): GraphPositions {
  const positions: GraphPositions = {};
  const docYPositions = spreadPositions(documentNodes.length, 16, 84);
  const attributeYPositions = spreadPositions(attributeNodes.length, 12, 88);

  documentNodes.forEach((node, index) => {
    positions[node.id] = { x: 24, y: docYPositions[index] ?? 50 };
  });
  attributeNodes.forEach((node, index) => {
    positions[node.id] = { x: 76, y: attributeYPositions[index] ?? 50 };
  });

  return positions;
}

function spreadPositions(count: number, min: number, max: number) {
  if (count <= 1) {
    return [50];
  }
  const step = (max - min) / (count - 1);
  return Array.from({ length: count }, (_, index) => min + step * index);
}

function documentNodeId(docId: string) {
  return `doc:${docId}`;
}

function attributeLabel(tone: Exclude<GraphNodeTone, "document" | "selectedDocument">, count: number) {
  const baseLabel = {
    access: "Access",
    collection: "Collection",
    domain: "Domain",
    sensitivity: "Sensitivity",
    topic: "Topic",
  }[tone];
  return count > 1 ? `${baseLabel} · ${count}` : baseLabel;
}

function graphAttributeIcon(tone: Exclude<GraphNodeTone, "document" | "selectedDocument">) {
  const iconByTone: Record<Exclude<GraphNodeTone, "document" | "selectedDocument">, BindexIconName> = {
    access: "automatic-access",
    collection: "database",
    domain: "folder",
    sensitivity: "lock",
    topic: "hashtag",
  };
  const iconName = iconByTone[tone];
  return <BindexIcon name={iconName} className="h-4 w-4" />;
}

function clampNodePoint(point: GraphPoint) {
  return {
    x: Math.min(96, Math.max(4, point.x)),
    y: Math.min(96, Math.max(4, point.y)),
  };
}

function clampPanDelta(positions: GraphPositions, deltaX: number, deltaY: number) {
  const points = Object.values(positions);
  return {
    x: clampDelta(deltaX, Math.min(...points.map((point) => point.x)), Math.max(...points.map((point) => point.x))),
    y: clampDelta(deltaY, Math.min(...points.map((point) => point.y)), Math.max(...points.map((point) => point.y))),
  };
}

function clampDelta(delta: number, minValue: number, maxValue: number) {
  const minPan = -20 - minValue;
  const maxPan = 120 - maxValue;
  return Math.min(maxPan, Math.max(minPan, delta));
}
