/**
 * Exact TypeScript mirror of backend/app/schemas.py.
 */

export type NodeType =
  | "problem"
  | "methodology"
  | "dataset"
  | "metric"
  | "limitation"
  | "equation";

export type EdgeRelation =
  | "uses"
  | "solves"
  | "outperforms"
  | "evaluated_on"
  | "mitigates"
  | "extends";

export interface PaperNode {
  id: string;
  label: string;
  type: NodeType;
  summary: string;
  latex: string | null;
  source_quote: string | null;
  page_number: number | null;
  quote_verified: boolean;
}

export interface PaperEdge {
  source: string;
  target: string;
  relation: EdgeRelation;
  label: string;
}

export interface PaperGraph {
  arxiv_id: string;
  arxiv_version: string | null;
  content_hash: string;
  title: string;
  authors: string[];
  published: string;
  abstract: string;
  nodes: PaperNode[];
  edges: PaperEdge[];
}

export interface HealthResponse {
  status: string;
}
