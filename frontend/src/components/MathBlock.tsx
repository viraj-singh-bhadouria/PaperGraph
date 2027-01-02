"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import katex from "katex";
import { Check, Copy } from "lucide-react";

export interface MathBlockProps {
  latex: string;
}

const COPY_FEEDBACK_MS = 1800;

function stripMathDelimiters(raw: string): string {
  const trimmed = raw.trim();
  if (trimmed.startsWith("$$") && trimmed.endsWith("$$") && trimmed.length >= 4) {
    return trimmed.slice(2, -2).trim();
  }
  if (trimmed.startsWith("$") && trimmed.endsWith("$") && trimmed.length >= 2) {
    return trimmed.slice(1, -1).trim();
  }
  return trimmed;
}

export function MathBlock({ latex }: MathBlockProps) {
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const cleanLatex = useMemo(() => stripMathDelimiters(latex), [latex]);

  const rendered = useMemo(() => {
    try {
      const html = katex.renderToString(cleanLatex, {
        displayMode: true,
        throwOnError: false,
        strict: false,
      });
      return { html, failed: html.trim().length === 0 };
    } catch {
      return { html: "", failed: true };
    }
  }, [cleanLatex]);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        clearTimeout(timerRef.current);
      }
    };
  }, []);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(cleanLatex);
      setCopied(true);
      if (timerRef.current !== null) {
        clearTimeout(timerRef.current);
      }
      timerRef.current = setTimeout(() => setCopied(false), COPY_FEEDBACK_MS);
    } catch {
      // Clipboard API may be unavailable in restricted browser contexts.
    }
  };

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          Equation
        </span>
        <button
          type="button"
          onClick={handleCopy}
          aria-label="Copy LaTeX equation"
          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900"
        >
          {copied ? (
            <>
              <Check className="h-3 w-3 text-emerald-600" aria-hidden="true" />
              Copied!
            </>
          ) : (
            <>
              <Copy className="h-3 w-3" aria-hidden="true" />
              Copy LaTeX
            </>
          )}
        </button>
      </div>

      {rendered.failed ? (
        <div className="space-y-1 rounded-lg border border-amber-200 bg-amber-50/60 p-3">
          <div className="text-[11px] font-medium text-amber-800">
            Raw equation (render failed)
          </div>
          <pre className="overflow-x-auto font-mono text-xs leading-relaxed text-slate-800">
            <code>{cleanLatex}</code>
          </pre>
        </div>
      ) : (
        <div
          className="overflow-x-auto rounded-lg border border-violet-200 bg-violet-50/60 px-3 py-2.5 text-sm text-violet-950"
          dangerouslySetInnerHTML={{ __html: rendered.html }}
        />
      )}
    </div>
  );
}
