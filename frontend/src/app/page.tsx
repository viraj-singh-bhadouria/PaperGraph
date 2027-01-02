"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Check,
  Clock,
  Copy,
  Download,
  GitFork,
  Loader2,
  Sparkles,
} from "lucide-react";

import { GraphCanvas } from "@/components/GraphCanvas";
import { HistoryDrawer } from "@/components/HistoryDrawer";
import { NodeInspectorPanel } from "@/components/NodeInspectorPanel";
import { PaperInputBar } from "@/components/PaperInputBar";
import {
  ApiError,
  analyzeArxivPaper,
  fetchCachedPaper,
  uploadPaperPdf,
} from "@/lib/api";
import {
  buildMarkdownFilename,
  exportToMarkdown,
  exportToMermaid,
} from "@/lib/exporters";
import { SAMPLE_PAPER_GRAPH } from "@/lib/sampleGraph";
import type { PaperGraph, PaperNode } from "@/types/papergraph";

const EXPORT_FEEDBACK_MS = 1800;

export default function HomePage() {
  const [graph, setGraph] = useState<PaperGraph | null>(null);
  const [selectedNode, setSelectedNode] = useState<PaperNode | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [mermaidCopied, setMermaidCopied] = useState(false);
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const handleCopyMermaid = useCallback(async () => {
    if (!graph) {
      return;
    }
    try {
      await navigator.clipboard.writeText(exportToMermaid(graph));
      setMermaidCopied(true);
      if (copyTimerRef.current !== null) {
        clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = setTimeout(
        () => setMermaidCopied(false),
        EXPORT_FEEDBACK_MS
      );
    } catch {
      setErrorMessage("Unable to access clipboard. Check browser permissions.");
    }
  }, [graph]);

  const handleDownloadMarkdown = useCallback(() => {
    if (!graph) {
      return;
    }
    const markdown = exportToMarkdown(graph);
    const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = buildMarkdownFilename(graph);
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  }, [graph]);

  const handleAnalyzeArxiv = useCallback(
    async (arxivInput: string, forceRefresh: boolean) => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const result = await analyzeArxivPaper(arxivInput, forceRefresh);
        setGraph(result);
        setSelectedNode(null);
      } catch (error: unknown) {
        const message =
          error instanceof ApiError
            ? error.message
            : "An unexpected error occurred while analyzing the paper.";
        setErrorMessage(message);
      } finally {
        setIsLoading(false);
      }
    },
    []
  );

  const handleUploadPdf = useCallback(
    async (file: File, forceRefresh: boolean) => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const result = await uploadPaperPdf(file, forceRefresh);
        setGraph(result);
        setSelectedNode(null);
      } catch (error: unknown) {
        const message =
          error instanceof ApiError
            ? error.message
            : "An unexpected error occurred while processing the PDF.";
        setErrorMessage(message);
      } finally {
        setIsLoading(false);
      }
    },
    []
  );

  const handleLoadSample = useCallback(() => {
    setErrorMessage(null);
    setGraph(SAMPLE_PAPER_GRAPH);
    setSelectedNode(SAMPLE_PAPER_GRAPH.nodes[1] ?? null);
  }, []);

  const handleSelectCachedPaper = useCallback(async (contentHash: string) => {
    setHistoryOpen(false);
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const result = await fetchCachedPaper(contentHash);
      setGraph(result);
      setSelectedNode(null);
    } catch (error: unknown) {
      const message =
        error instanceof ApiError
          ? error.message
          : "Unable to load the selected cached paper.";
      setErrorMessage(message);
    } finally {
      setIsLoading(false);
    }
  }, []);

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50 text-slate-900">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-2.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
            <GitFork className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-sm font-bold tracking-tight text-slate-900">
              PaperGraph
            </h1>
            <p className="text-[11px] text-slate-500">
              Grounded AI research paper synthesizer
            </p>
          </div>
        </div>

        <div className="flex min-w-0 flex-wrap items-center gap-2 text-xs">
          {graph && (
            <>
              <span className="max-w-[300px] truncate font-semibold text-slate-800">
                {graph.title}
              </span>
              {graph.authors.length > 0 && (
                <span className="hidden max-w-[180px] truncate text-slate-500 xl:inline">
                  {graph.authors.slice(0, 2).join(", ")}
                  {graph.authors.length > 2 ? " et al." : ""}
                </span>
              )}
              <span className="rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 font-mono text-[11px] font-medium text-indigo-700">
                {graph.arxiv_id}
                {graph.arxiv_version ? ` · ${graph.arxiv_version}` : ""}
              </span>

              <div className="ml-1 inline-flex items-center gap-1.5 border-l border-slate-200 pl-2">
                <button
                  type="button"
                  onClick={handleCopyMermaid}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 transition-colors hover:bg-slate-50"
                >
                  {mermaidCopied ? (
                    <>
                      <Check
                        className="h-3 w-3 text-emerald-600"
                        aria-hidden="true"
                      />
                      Copied!
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3" aria-hidden="true" />
                      Copy Mermaid
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={handleDownloadMarkdown}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 transition-colors hover:bg-slate-50"
                >
                  <Download className="h-3 w-3" aria-hidden="true" />
                  Download .md
                </button>
              </div>
            </>
          )}

          <button
            type="button"
            onClick={() => setHistoryOpen(true)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700 transition-colors hover:bg-slate-100"
          >
            <Clock className="h-3 w-3" aria-hidden="true" />
            History
          </button>
        </div>
      </header>

      <PaperInputBar
        isLoading={isLoading}
        onAnalyzeArxiv={handleAnalyzeArxiv}
        onUploadPdf={handleUploadPdf}
        onLoadSample={handleLoadSample}
      />

      {errorMessage && (
        <div
          role="alert"
          className="flex items-center gap-2 border-b border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-800"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMessage}</span>
        </div>
      )}

      <main className="flex min-h-0 flex-1 flex-col overflow-hidden md:flex-row">
        <section className="relative min-h-[360px] flex-1 overflow-hidden">
          {isLoading ? (
            <div className="flex h-full flex-col items-center justify-center gap-4 bg-slate-50 p-6">
              <div className="flex items-center gap-2 text-sm font-medium text-slate-700">
                <Loader2
                  className="h-5 w-5 animate-spin text-indigo-600"
                  aria-hidden="true"
                />
                Fetching PDF → Extracting text → Building knowledge graph...
              </div>
              <div className="grid w-full max-w-xl grid-cols-3 gap-3 opacity-60">
                <div className="h-24 animate-pulse rounded-xl border border-slate-200 bg-white" />
                <div className="h-24 animate-pulse rounded-xl border border-slate-200 bg-white" />
                <div className="h-24 animate-pulse rounded-xl border border-slate-200 bg-white" />
              </div>
            </div>
          ) : graph ? (
            <GraphCanvas
              graph={graph}
              selectedNodeId={selectedNode?.id ?? null}
              onSelectNode={setSelectedNode}
            />
          ) : (
            <div className="flex h-full flex-col items-center justify-center bg-slate-50 p-8 text-center">
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-indigo-100 bg-indigo-50 text-indigo-600">
                <GitFork className="h-6 w-6" aria-hidden="true" />
              </div>
              <h2 className="text-lg font-semibold text-slate-900">
                Explore a research paper as a knowledge graph
              </h2>
              <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-600">
                Paste an arXiv URL or ID above, upload a PDF, or preview the
                workspace immediately using the sample graph.
              </p>
              <button
                type="button"
                onClick={handleLoadSample}
                className="mt-5 inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-slate-800"
              >
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                Load Sample Graph (Attention Is All You Need)
              </button>
            </div>
          )}
        </section>

        <NodeInspectorPanel
          graph={graph}
          selectedNode={selectedNode}
          onClose={() => setSelectedNode(null)}
        />
      </main>

      <HistoryDrawer
        isOpen={historyOpen}
        activeContentHash={graph?.content_hash ?? null}
        onClose={() => setHistoryOpen(false)}
        onSelectPaper={handleSelectCachedPaper}
      />
    </div>
  );
}
