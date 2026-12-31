"use client";

import { useRef, useState, type DragEvent, type FormEvent } from "react";
import {
  AlertCircle,
  FileUp,
  Link2,
  Loader2,
  Sparkles,
} from "lucide-react";

const MAX_CLIENT_UPLOAD_MB = 15;
const MAX_CLIENT_UPLOAD_BYTES = MAX_CLIENT_UPLOAD_MB * 1024 * 1024;

type InputMode = "arxiv" | "upload";

export interface PaperInputBarProps {
  isLoading: boolean;
  onAnalyzeArxiv: (arxivInput: string, forceRefresh: boolean) => Promise<void>;
  onUploadPdf: (file: File, forceRefresh: boolean) => Promise<void>;
  onLoadSample: () => void;
}

export function PaperInputBar({
  isLoading,
  onAnalyzeArxiv,
  onUploadPdf,
  onLoadSample,
}: PaperInputBarProps) {
  const [mode, setMode] = useState<InputMode>("arxiv");
  const [arxivInput, setArxivInput] = useState("");
  const [forceRefresh, setForceRefresh] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleArxivSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = arxivInput.trim();
    if (!trimmed) {
      setValidationError("Enter an arXiv URL or paper ID (e.g., 1706.03762).");
      return;
    }
    setValidationError(null);
    await onAnalyzeArxiv(trimmed, forceRefresh);
  };

  const validateAndUpload = async (file: File) => {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setValidationError("Only .pdf files are supported.");
      return;
    }
    if (file.size === 0) {
      setValidationError("The selected PDF file is empty.");
      return;
    }
    if (file.size > MAX_CLIENT_UPLOAD_BYTES) {
      setValidationError(
        `PDF exceeds the ${MAX_CLIENT_UPLOAD_MB} MB upload limit.`
      );
      return;
    }
    setValidationError(null);
    await onUploadPdf(file, forceRefresh);
  };

  const handleFileChange = async (
    event: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    await validateAndUpload(file);
  };

  const handleDrop = async (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (isLoading) {
      return;
    }
    const file = event.dataTransfer.files?.[0];
    if (!file) {
      return;
    }
    await validateAndUpload(file);
  };

  return (
    <div className="space-y-2 border-b border-slate-200 bg-white px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5">
          <button
            type="button"
            onClick={() => {
              setMode("arxiv");
              setValidationError(null);
            }}
            disabled={isLoading}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              mode === "arxiv"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
            arXiv URL / ID
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("upload");
              setValidationError(null);
            }}
            disabled={isLoading}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              mode === "upload"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <FileUp className="h-3.5 w-3.5" aria-hidden="true" />
            Upload PDF
          </button>
        </div>

        <div className="flex items-center gap-3">
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-slate-600 select-none">
            <input
              type="checkbox"
              checked={forceRefresh}
              onChange={(event) => setForceRefresh(event.target.checked)}
              disabled={isLoading}
              className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            />
            Force refresh
          </label>

          <button
            type="button"
            onClick={() => {
              setValidationError(null);
              onLoadSample();
            }}
            disabled={isLoading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5 text-indigo-500" aria-hidden="true" />
            Load Sample Graph
          </button>
        </div>
      </div>

      {mode === "arxiv" ? (
        <form onSubmit={handleArxivSubmit} className="flex flex-wrap gap-2">
          <input
            type="text"
            value={arxivInput}
            onChange={(event) => {
              setArxivInput(event.target.value);
              if (validationError) {
                setValidationError(null);
              }
            }}
            disabled={isLoading}
            placeholder="Paste arXiv URL or ID (e.g., https://arxiv.org/abs/1706.03762 or 1706.03762)"
            className="min-w-[240px] flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-100 disabled:text-slate-500"
          />
          <button
            type="submit"
            disabled={isLoading}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-400"
          >
            {isLoading && (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            )}
            {isLoading ? "Analyzing..." : "Analyze Paper"}
          </button>
        </form>
      ) : (
        <div
          onDragOver={(event) => {
            event.preventDefault();
            if (!isLoading) {
              setIsDragging(true);
            }
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          onClick={() => {
            if (!isLoading) {
              fileInputRef.current?.click();
            }
          }}
          role="button"
          tabIndex={0}
          onKeyDown={(event) => {
            if ((event.key === "Enter" || event.key === " ") && !isLoading) {
              event.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          className={`flex cursor-pointer items-center justify-center gap-3 rounded-lg border-2 border-dashed px-4 py-3 text-sm transition-colors ${
            isDragging
              ? "border-indigo-500 bg-indigo-50 text-indigo-800"
              : "border-slate-300 bg-slate-50 text-slate-600 hover:border-slate-400 hover:bg-slate-100"
          } ${isLoading ? "pointer-events-none opacity-60" : ""}`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            onChange={handleFileChange}
            disabled={isLoading}
            className="hidden"
          />
          {isLoading ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <FileUp className="h-4 w-4" aria-hidden="true" />
          )}
          <span>
            {isLoading
              ? "Processing uploaded PDF..."
              : `Drop a .pdf file here or click to browse (max ${MAX_CLIENT_UPLOAD_MB} MB)`}
          </span>
        </div>
      )}

      {validationError && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{validationError}</span>
        </div>
      )}
    </div>
  );
}
