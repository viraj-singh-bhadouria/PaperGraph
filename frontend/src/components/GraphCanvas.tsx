"use client";

import "@xyflow/react/dist/style.css";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type NodeMouseHandler,
  type NodeTypes,
} from "@xyflow/react";
import { ArrowDown, ArrowRight } from "lucide-react";

import {
  NODE_TYPE_THEMES,
  PaperNodeCard,
} from "@/components/PaperNodeCard";
import {
  layoutPaperGraph,
  type LayoutDirection,
  type PaperFlowNode,
} from "@/lib/layout";
import type { PaperGraph, PaperNode } from "@/types/papergraph";

const FIT_VIEW_PADDING = 0.18;
const FIT_VIEW_DURATION_MS = 280;
const MIN_ZOOM = 0.25;
const MAX_ZOOM = 1.75;

const NODE_TYPES: NodeTypes = {
  paperNode: PaperNodeCard,
};

export interface GraphCanvasProps {
  graph: PaperGraph;
  selectedNodeId: string | null;
  onSelectNode: (node: PaperNode | null) => void;
}

interface FitViewControllerProps {
  graphKey: string;
  direction: LayoutDirection;
}

function FitViewController({ graphKey, direction }: FitViewControllerProps) {
  const { fitView } = useReactFlow();

  useEffect(() => {
    const frameId = requestAnimationFrame(() => {
      void fitView({ padding: FIT_VIEW_PADDING, duration: FIT_VIEW_DURATION_MS });
    });
    return () => cancelAnimationFrame(frameId);
  }, [graphKey, direction, fitView]);

  return null;
}

function GraphCanvasInner({
  graph,
  selectedNodeId,
  onSelectNode,
}: GraphCanvasProps) {
  const [direction, setDirection] = useState<LayoutDirection>("TB");

  const graphKey = `${graph.arxiv_id}::${graph.arxiv_version ?? ""}::${graph.content_hash}`;

  // Memoize dagre layout strictly on graph identity + direction (never selectedNodeId).
  const layoutResult = useMemo(
    () => layoutPaperGraph(graph, direction),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [graphKey, direction]
  );

  const nodes = useMemo(
    () =>
      layoutResult.nodes.map((node) => {
        const isSelected = node.id === selectedNodeId;
        return {
          ...node,
          selected: isSelected,
          data: {
            ...node.data,
            isSelected,
          },
        };
      }),
    [layoutResult.nodes, selectedNodeId]
  );

  const handleNodeClick: NodeMouseHandler<PaperFlowNode> = useCallback(
    (_event, node) => {
      onSelectNode(node.data.paperNode);
    },
    [onSelectNode]
  );

  const handlePaneClick = useCallback(() => {
    onSelectNode(null);
  }, [onSelectNode]);

  const getMiniMapNodeColor = useCallback((node: PaperFlowNode) => {
    const nodeType = node.data?.paperNode?.type;
    return nodeType ? NODE_TYPE_THEMES[nodeType].minimapColor : "#94a3b8";
  }, []);

  return (
    <div className="relative h-full min-h-[420px] w-full bg-slate-50">
      <div className="absolute right-3 top-3 z-10 inline-flex items-center rounded-lg border border-slate-200 bg-white/95 p-0.5 shadow-sm backdrop-blur">
        <button
          type="button"
          onClick={() => setDirection("TB")}
          className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
            direction === "TB"
              ? "bg-slate-900 text-white"
              : "text-slate-600 hover:bg-slate-100"
          }`}
          aria-pressed={direction === "TB"}
        >
          <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
          TB
        </button>
        <button
          type="button"
          onClick={() => setDirection("LR")}
          className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
            direction === "LR"
              ? "bg-slate-900 text-white"
              : "text-slate-600 hover:bg-slate-100"
          }`}
          aria-pressed={direction === "LR"}
        >
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          LR
        </button>
      </div>

      <ReactFlow<PaperFlowNode>
        nodes={nodes}
        edges={layoutResult.edges}
        nodeTypes={NODE_TYPES}
        onNodeClick={handleNodeClick}
        onPaneClick={handlePaneClick}
        minZoom={MIN_ZOOM}
        maxZoom={MAX_ZOOM}
        fitView
        fitViewOptions={{ padding: FIT_VIEW_PADDING }}
        proOptions={{ hideAttribution: true }}
        nodesDraggable
        nodesConnectable={false}
        elementsSelectable
      >
        <FitViewController graphKey={graphKey} direction={direction} />
        <Background
          variant={BackgroundVariant.Dots}
          gap={20}
          size={1.25}
          color="#cbd5e1"
        />
        <Controls position="bottom-left" showInteractive={false} />
        <MiniMap
          position="bottom-right"
          pannable
          zoomable
          nodeColor={getMiniMapNodeColor}
          className="!rounded-lg !border !border-slate-200 !bg-white/90 !shadow-sm"
        />
      </ReactFlow>
    </div>
  );
}

export function GraphCanvas(props: GraphCanvasProps) {
  return (
    <ReactFlowProvider>
      <GraphCanvasInner {...props} />
    </ReactFlowProvider>
  );
}
