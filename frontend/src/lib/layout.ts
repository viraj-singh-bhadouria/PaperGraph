import dagre from "@dagrejs/dagre";
import {
  MarkerType,
  Position,
  type Edge,
  type Node,
} from "@xyflow/react";

import type { PaperEdge, PaperGraph, PaperNode } from "@/types/papergraph";

export type LayoutDirection = "TB" | "LR";

export interface PaperFlowNodeData extends Record<string, unknown> {
  paperNode: PaperNode;
  isSelected: boolean;
}

export type PaperFlowNode = Node<PaperFlowNodeData, "paperNode">;
export type PaperFlowEdge = Edge;

export const NODE_WIDTH = 264;
export const NODE_HEIGHT = 136;

const RANK_SEP = 92;
const NODE_SEP = 56;
const EDGE_SEP = 28;
const GRAPH_MARGIN_X = 48;
const GRAPH_MARGIN_Y = 48;
const EDGE_ARROW_SIZE = 18;
const EDGE_STROKE_WIDTH = 1.75;
const EDGE_STROKE_COLOR = "#64748b";
const EDGE_LABEL_BG_PADDING: [number, number] = [6, 3];
const EDGE_LABEL_BORDER_RADIUS = 6;

function toFlowEdge(edge: PaperEdge, index: number): PaperFlowEdge {
  return {
    id: `${edge.source}__${edge.relation}__${edge.target}__${index}`,
    source: edge.source,
    target: edge.target,
    type: "smoothstep",
    label: edge.label,
    markerEnd: {
      type: MarkerType.ArrowClosed,
      width: EDGE_ARROW_SIZE,
      height: EDGE_ARROW_SIZE,
      color: EDGE_STROKE_COLOR,
    },
    style: {
      stroke: EDGE_STROKE_COLOR,
      strokeWidth: EDGE_STROKE_WIDTH,
    },
    labelStyle: {
      fill: "#334155",
      fontSize: 11,
      fontWeight: 500,
    },
    labelBgStyle: {
      fill: "#ffffff",
      fillOpacity: 0.92,
      stroke: "#cbd5e1",
      strokeWidth: 1,
    },
    labelBgPadding: EDGE_LABEL_BG_PADDING,
    labelBgBorderRadius: EDGE_LABEL_BORDER_RADIUS,
  };
}

export function layoutPaperGraph(
  graph: PaperGraph,
  direction: LayoutDirection = "TB"
): { nodes: PaperFlowNode[]; edges: PaperFlowEdge[] } {
  const dagreGraph = new dagre.graphlib.Graph();
  dagreGraph.setDefaultEdgeLabel(() => ({}));
  dagreGraph.setGraph({
    rankdir: direction,
    ranksep: RANK_SEP,
    nodesep: NODE_SEP,
    edgesep: EDGE_SEP,
    marginx: GRAPH_MARGIN_X,
    marginy: GRAPH_MARGIN_Y,
  });

  for (const node of graph.nodes) {
    dagreGraph.setNode(node.id, { width: NODE_WIDTH, height: NODE_HEIGHT });
  }

  for (const edge of graph.edges) {
    dagreGraph.setEdge(edge.source, edge.target);
  }

  dagre.layout(dagreGraph);

  const isHorizontal = direction === "LR";
  const sourcePosition = isHorizontal ? Position.Right : Position.Bottom;
  const targetPosition = isHorizontal ? Position.Left : Position.Top;

  const nodes: PaperFlowNode[] = graph.nodes.map((paperNode: PaperNode) => {
    const position = dagreGraph.node(paperNode.id);
    const x = position ? position.x - NODE_WIDTH / 2 : 0;
    const y = position ? position.y - NODE_HEIGHT / 2 : 0;

    return {
      id: paperNode.id,
      type: "paperNode",
      position: { x, y },
      sourcePosition,
      targetPosition,
      width: NODE_WIDTH,
      data: {
        paperNode,
        isSelected: false,
      },
    };
  });

  const edges = graph.edges.map(toFlowEdge);
  return { nodes, edges };
}
