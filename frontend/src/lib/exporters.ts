import type { NodeType, PaperGraph, PaperNode } from "@/types/papergraph";

const NODE_TYPE_ORDER: readonly NodeType[] = [
  "problem",
  "methodology",
  "equation",
  "dataset",
  "metric",
  "limitation",
];

const NODE_TYPE_LABELS: Record<NodeType, string> = {
  problem: "Problem",
  methodology: "Methodology",
  equation: "Equation",
  dataset: "Dataset",
  metric: "Metric",
  limitation: "Limitation",
};

const MERMAID_CLASS_DEFS: readonly string[] = [
  "classDef problem fill:#fef3c7,stroke:#f59e0b,color:#92400e,stroke-width:1.5px",
  "classDef methodology fill:#dbeafe,stroke:#2563eb,color:#1e3a8a,stroke-width:2px",
  "classDef equation fill:#ede9fe,stroke:#8b5cf6,color:#5b21b6,stroke-width:1.5px",
  "classDef dataset fill:#d1fae5,stroke:#10b981,color:#065f46,stroke-width:1.5px",
  "classDef metric fill:#cffafe,stroke:#06b6d4,color:#155e75,stroke-width:1.5px",
  "classDef limitation fill:#ffe4e6,stroke:#f43f5e,color:#9f1239,stroke-width:1.5px",
];

const MERMAID_RESERVED_IDS = new Set([
  "end",
  "subgraph",
  "graph",
  "flowchart",
  "class",
  "classdef",
  "style",
  "click",
  "linkstyle",
]);

function sanitizeMermaidId(rawId: string, usedIds: Map<string, string>): string {
  const existing = usedIds.get(rawId);
  if (existing) {
    return existing;
  }

  let base = rawId.replace(/[^A-Za-z0-9_]/g, "_").replace(/_+/g, "_");
  if (!base || /^\d/.test(base) || MERMAID_RESERVED_IDS.has(base.toLowerCase())) {
    base = `n_${base || "node"}`;
  }

  const takenValues = new Set(usedIds.values());
  let candidate = base;
  let suffix = 2;
  while (takenValues.has(candidate)) {
    candidate = `${base}_${suffix}`;
    suffix += 1;
  }

  usedIds.set(rawId, candidate);
  return candidate;
}

function sanitizeMermaidLabel(raw: string): string {
  return raw
    .replace(/\r?\n/g, " ")
    .replace(/["`]/g, "'")
    .replace(/[\[\]{}]/g, " ")
    .replace(/[|<>]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function escapeMarkdownTableCell(raw: string): string {
  return raw.replace(/\r?\n/g, " ").replace(/\|/g, "\\|").trim();
}

function stripLatexWrappers(raw: string): string {
  const trimmed = raw.trim();
  if (trimmed.startsWith("$$") && trimmed.endsWith("$$") && trimmed.length >= 4) {
    return trimmed.slice(2, -2).trim();
  }
  if (trimmed.startsWith("$") && trimmed.endsWith("$") && trimmed.length >= 2) {
    return trimmed.slice(1, -1).trim();
  }
  return trimmed;
}

export function exportToMermaid(graph: PaperGraph): string {
  const lines: string[] = ["flowchart TD"];
  const idMap = new Map<string, string>();

  for (const node of graph.nodes) {
    const safeId = sanitizeMermaidId(node.id, idMap);
    const typeLabel = NODE_TYPE_LABELS[node.type];
    const safeTitle = sanitizeMermaidLabel(node.label);
    lines.push(`    ${safeId}["${typeLabel}: ${safeTitle}"]:::${node.type}`);
  }

  if (graph.nodes.length > 0 && graph.edges.length > 0) {
    lines.push("");
  }

  for (const edge of graph.edges) {
    const sourceId = idMap.get(edge.source);
    const targetId = idMap.get(edge.target);
    if (!sourceId || !targetId) {
      continue;
    }
    const label = sanitizeMermaidLabel(edge.label || edge.relation);
    lines.push(`    ${sourceId} -->|"${label}"| ${targetId}`);
  }

  lines.push("");
  for (const classDef of MERMAID_CLASS_DEFS) {
    lines.push(`    ${classDef}`);
  }

  return lines.join("\n");
}

function formatNodeSection(node: PaperNode): string {
  const parts: string[] = [];
  const meta: string[] = [];
  if (node.page_number !== null) {
    meta.push(`p. ${node.page_number}`);
  }
  meta.push(node.quote_verified ? "Verified Quote" : "Unverified");

  parts.push(`#### ${node.label} _(${meta.join(" · ")})_`);
  parts.push("");
  parts.push(node.summary);

  if (node.latex) {
    parts.push("");
    parts.push("$$");
    parts.push(stripLatexWrappers(node.latex));
    parts.push("$$");
  }

  if (node.source_quote) {
    parts.push("");
    const quoted = node.source_quote
      .trim()
      .split(/\r?\n/)
      .map((line) => `> ${line}`)
      .join("\n");
    parts.push(quoted);
  }

  return parts.join("\n");
}

export function exportToMarkdown(graph: PaperGraph): string {
  const verifiedCount = graph.nodes.filter((n) => n.quote_verified).length;
  const sourceTag = graph.arxiv_version
    ? `${graph.arxiv_id} (${graph.arxiv_version})`
    : graph.arxiv_id;

  const lines: string[] = [`# ${graph.title}`, ""];

  if (graph.authors.length > 0) {
    lines.push(`- **Authors:** ${graph.authors.join(", ")}`);
  }
  lines.push(`- **Source:** \`${sourceTag}\``);
  if (graph.published) {
    lines.push(`- **Published:** ${graph.published}`);
  }
  lines.push(
    `- **Graph:** ${graph.nodes.length} nodes (${verifiedCount} verified quotes) · ${graph.edges.length} edges`
  );
  lines.push("");

  if (graph.abstract) {
    lines.push("## Abstract", "", graph.abstract, "");
  }

  lines.push("## Knowledge Graph Summary", "");
  lines.push("| Node | Type | Page | Verification |");
  lines.push("| :--- | :--- | :--- | :--- |");
  for (const node of graph.nodes) {
    const label = escapeMarkdownTableCell(node.label);
    const typeLabel = NODE_TYPE_LABELS[node.type];
    const page = node.page_number !== null ? `p. ${node.page_number}` : "—";
    const status = node.quote_verified ? "Verified" : "Unverified";
    lines.push(`| ${label} | ${typeLabel} | ${page} | ${status} |`);
  }
  lines.push("");

  lines.push("## Nodes", "");
  for (const nodeType of NODE_TYPE_ORDER) {
    const group = graph.nodes.filter((n) => n.type === nodeType);
    if (group.length === 0) {
      continue;
    }
    lines.push(`### ${NODE_TYPE_LABELS[nodeType]}`, "");
    for (const node of group) {
      lines.push(formatNodeSection(node), "");
    }
  }

  if (graph.edges.length > 0) {
    const labelsById = new Map(graph.nodes.map((n) => [n.id, n.label]));
    lines.push("## Connections", "");
    for (const edge of graph.edges) {
      const sourceLabel = labelsById.get(edge.source) ?? edge.source;
      const targetLabel = labelsById.get(edge.target) ?? edge.target;
      const detail = edge.label ? ` — ${edge.label}` : "";
      lines.push(`- **${sourceLabel}** → \`${edge.relation}\`${detail} → **${targetLabel}**`);
    }
    lines.push("");
  }

  lines.push("## Diagram (Mermaid)", "", "```mermaid", exportToMermaid(graph), "```");
  return lines.join("\n");
}

export function buildMarkdownFilename(graph: PaperGraph): string {
  const rawBase = graph.arxiv_version
    ? `${graph.arxiv_id}-${graph.arxiv_version}`
    : graph.arxiv_id;
  const safeBase = rawBase.replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "");
  return `papergraph-${safeBase || "notes"}.md`;
}
