"use client";

import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  FileText,
  X,
} from "lucide-react";

import { NODE_TYPE_THEMES } from "@/components/PaperNodeCard";
import type { PaperGraph, PaperNode } from "@/types/papergraph";

export interface NodeInspectorPanelProps {
  graph: PaperGraph | null;
  selectedNode: PaperNode | null;
  onClose: () => void;
}

export function NodeInspectorPanel({
  graph,
  selectedNode,
  onClose,
}: NodeInspectorPanelProps) {
  if (!selectedNode) {
    return (
      <aside className="flex h-full min-h-0 w-full flex-col overflow-y-auto border-t border-slate-200 bg-white p-5 pb-6 md:w-[340px] md:border-l md:border-t-0 lg:w-[380px]">
        {graph ? (
          <div className="space-y-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <BookOpen className="h-4 w-4" aria-hidden="true" />
              Paper Overview
            </div>

            <div className="space-y-2">
              <h2 className="text-base font-semibold leading-snug text-slate-900">
                {graph.title}
              </h2>
              {graph.authors.length > 0 && (
                <p className="text-xs leading-relaxed text-slate-600">
                  {graph.authors.join(", ")}
                </p>
              )}
              <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-medium">
                <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-slate-700">
                  {graph.arxiv_id}
                </span>
                {graph.arxiv_version && (
                  <span className="rounded-md bg-indigo-50 px-2 py-0.5 font-mono text-indigo-700">
                    {graph.arxiv_version}
                  </span>
                )}
                {graph.published && (
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-600">
                    {graph.published}
                  </span>
                )}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Nodes</div>
                <div className="text-lg font-semibold text-slate-900">
                  {graph.nodes.length}
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Edges</div>
                <div className="text-lg font-semibold text-slate-900">
                  {graph.edges.length}
                </div>
              </div>
            </div>

            {graph.abstract && (
              <div className="space-y-1.5">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Abstract
                </h3>
                <p className="text-xs leading-relaxed text-slate-700">
                  {graph.abstract}
                </p>
              </div>
            )}

            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-3 text-xs text-slate-600">
              Select any node in the graph to inspect its explanation, equation,
              page citation, and quote verification status.
            </div>
          </div>
        ) : (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <FileText
              className="mb-3 h-8 w-8 text-slate-300"
              aria-hidden="true"
            />
            <h2 className="text-sm font-semibold text-slate-800">
              Node Inspector
            </h2>
            <p className="mt-1 max-w-[240px] text-xs leading-relaxed text-slate-500">
              Analyze an arXiv paper, upload a PDF, or load the sample graph to
              inspect extracted concepts and verified source quotes.
            </p>
          </div>
        )}
      </aside>
    );
  }

  const theme = NODE_TYPE_THEMES[selectedNode.type];
  const { Icon } = theme;

  return (
    <aside className="flex h-full min-h-0 w-full flex-col overflow-y-auto border-t border-slate-200 bg-white md:w-[340px] md:border-l md:border-t-0 lg:w-[380px]">
      <div className={`h-1.5 w-full shrink-0 ${theme.accentBarClass}`} />

      <div className="flex-1 space-y-5 p-5 pb-6">
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${theme.badgeClass}`}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
              {theme.label}
            </span>
            {selectedNode.page_number !== null && (
              <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-600">
                p. {selectedNode.page_number}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close inspector"
            className="rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="space-y-2">
          <h2 className="text-lg font-semibold leading-snug text-slate-900">
            {selectedNode.label}
          </h2>
          <p className="text-sm leading-relaxed text-slate-700">
            {selectedNode.summary}
          </p>
        </div>

        {selectedNode.latex && (
          <div className="space-y-1.5">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Equation (LaTeX)
            </div>
            <pre className="overflow-x-auto rounded-lg border border-violet-200 bg-violet-50/60 p-3 font-mono text-xs leading-relaxed text-violet-950">
              <code>{selectedNode.latex}</code>
            </pre>
          </div>
        )}

        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Source Quote
            </span>
            {selectedNode.quote_verified ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                Verified Quote
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">
                <AlertCircle className="h-3 w-3" aria-hidden="true" />
                Unverified
              </span>
            )}
          </div>

          {selectedNode.source_quote ? (
            <blockquote className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs italic leading-relaxed text-slate-700">
              &ldquo;{selectedNode.source_quote}&rdquo;
            </blockquote>
          ) : (
            <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 p-3 text-xs text-slate-500">
              No verbatim source quote provided for this node.
            </p>
          )}
        </div>

        <div className="border-t border-slate-100 pt-3 text-[11px] text-slate-400">
          Node ID: <code className="font-mono text-slate-600">{selectedNode.id}</code>
        </div>
      </div>
    </aside>
  );
}
