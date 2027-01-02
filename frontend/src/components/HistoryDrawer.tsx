"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Clock,
  FileUp,
  Globe,
  Loader2,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";

import {
  ApiError,
  deleteCachedPaper,
  fetchPaperHistory,
} from "@/lib/api";
import type { PaperHistoryItem } from "@/types/papergraph";

export interface HistoryDrawerProps {
  isOpen: boolean;
  activeContentHash: string | null;
  onClose: () => void;
  onSelectPaper: (contentHash: string) => Promise<void>;
}

function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function HistoryDrawer({
  isOpen,
  activeContentHash,
  onClose,
  onSelectPaper,
}: HistoryDrawerProps) {
  const [items, setItems] = useState<PaperHistoryItem[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [deletingHash, setDeletingHash] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await fetchPaperHistory();
      setItems(data);
    } catch (error: unknown) {
      setErrorMessage(
        error instanceof ApiError
          ? error.message
          : "Unable to load cached paper history."
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isOpen) {
      return;
    }

    let cancelled = false;
    fetchPaperHistory()
      .then((data) => {
        if (!cancelled) {
          setItems(data);
          setErrorMessage(null);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setErrorMessage(
            error instanceof ApiError
              ? error.message
              : "Unable to load cached paper history."
          );
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoading(false);
        }
      });

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      cancelled = true;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen, onClose]);

  const handleDelete = async (
    event: React.MouseEvent<HTMLButtonElement>,
    contentHash: string
  ) => {
    event.stopPropagation();
    const previous = items;
    setDeletingHash(contentHash);
    setErrorMessage(null);
    setItems((current) =>
      current.filter((item) => item.content_hash !== contentHash)
    );

    try {
      await deleteCachedPaper(contentHash);
    } catch (error: unknown) {
      setItems(previous);
      setErrorMessage(
        error instanceof ApiError
          ? error.message
          : "Failed to delete cached paper."
      );
    } finally {
      setDeletingHash(null);
    }
  };

  if (!isOpen) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label="Paper history"
    >
      <div
        className="fixed inset-0 bg-slate-900/30 backdrop-blur-[1px]"
        onClick={onClose}
        aria-hidden="true"
      />

      <aside className="relative z-10 flex h-full w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-slate-600" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-slate-900">
              Paper History
            </h2>
            {!isLoading && (
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                {items.length}
              </span>
            )}
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => void loadHistory()}
              disabled={isLoading}
              aria-label="Refresh history"
              className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50"
            >
              <RefreshCw
                className={`h-4 w-4 ${isLoading ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close history drawer"
              className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        {errorMessage && (
          <div
            role="alert"
            className="mx-4 mt-3 flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800"
          >
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{errorMessage}</span>
          </div>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          {isLoading && items.length === 0 ? (
            <div className="flex h-40 items-center justify-center gap-2 text-xs text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Loading cached papers...
            </div>
          ) : items.length === 0 ? (
            <div className="flex h-48 flex-col items-center justify-center text-center">
              <Clock
                className="mb-2 h-8 w-8 text-slate-300"
                aria-hidden="true"
              />
              <p className="text-sm font-medium text-slate-700">
                No cached papers yet
              </p>
              <p className="mt-1 max-w-[240px] text-xs text-slate-500">
                Analyze an arXiv paper or upload a PDF to save it here for
                instant switching.
              </p>
            </div>
          ) : (
            <ul className="space-y-2">
              {items.map((item) => {
                const isActive = item.content_hash === activeContentHash;
                const isUpload = item.source_type === "upload";
                const timestamp = formatTimestamp(item.created_at);

                return (
                  <li key={item.content_hash}>
                    <div
                      role="button"
                      tabIndex={0}
                      onClick={() => void onSelectPaper(item.content_hash)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          void onSelectPaper(item.content_hash);
                        }
                      }}
                      className={`group flex cursor-pointer items-start justify-between gap-3 rounded-xl border p-3 transition-colors ${
                        isActive
                          ? "border-indigo-300 bg-indigo-50/70"
                          : "border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50"
                      }`}
                    >
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                              isUpload
                                ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                : "border-indigo-200 bg-indigo-50 text-indigo-700"
                            }`}
                          >
                            {isUpload ? (
                              <FileUp className="h-2.5 w-2.5" aria-hidden="true" />
                            ) : (
                              <Globe className="h-2.5 w-2.5" aria-hidden="true" />
                            )}
                            {isUpload ? "upload" : "arXiv"}
                          </span>
                          {!isUpload && item.arxiv_version && (
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                              {item.arxiv_version}
                            </span>
                          )}
                          {timestamp && (
                            <span className="text-[10px] text-slate-400">
                              {timestamp}
                            </span>
                          )}
                        </div>

                        <p className="line-clamp-2 text-xs font-semibold leading-snug text-slate-900">
                          {item.title}
                        </p>

                        <p className="text-[11px] text-slate-500">
                          {item.node_count} nodes · {item.edge_count} edges
                        </p>
                      </div>

                      <button
                        type="button"
                        onClick={(event) =>
                          void handleDelete(event, item.content_hash)
                        }
                        disabled={deletingHash === item.content_hash}
                        aria-label={`Delete ${item.title}`}
                        className="shrink-0 rounded-md p-1.5 text-slate-400 opacity-70 transition-colors hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100 disabled:opacity-40"
                      >
                        {deletingHash === item.content_hash ? (
                          <Loader2
                            className="h-3.5 w-3.5 animate-spin"
                            aria-hidden="true"
                          />
                        ) : (
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </aside>
    </div>
  );
}
