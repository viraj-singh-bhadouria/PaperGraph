"use client";

import {
  Handle,
  Position,
  type NodeProps,
} from "@xyflow/react";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Cpu,
  Database,
  ShieldAlert,
  Sigma,
  type LucideIcon,
} from "lucide-react";

import type { PaperFlowNode } from "@/lib/layout";
import type { NodeType } from "@/types/papergraph";

interface NodeTheme {
  label: string;
  Icon: LucideIcon;
  badgeClass: string;
  borderClass: string;
  accentBarClass: string;
  minimapColor: string;
}

export const NODE_TYPE_THEMES: Record<NodeType, NodeTheme> = {
  problem: {
    label: "Problem",
    Icon: AlertTriangle,
    badgeClass: "bg-amber-100 text-amber-800 border-amber-200",
    borderClass: "border-amber-300",
    accentBarClass: "bg-amber-500",
    minimapColor: "#f59e0b",
  },
  methodology: {
    label: "Methodology",
    Icon: Cpu,
    badgeClass: "bg-blue-100 text-blue-800 border-blue-200",
    borderClass: "border-2 border-blue-500",
    accentBarClass: "bg-blue-600",
    minimapColor: "#2563eb",
  },
  equation: {
    label: "Equation",
    Icon: Sigma,
    badgeClass: "bg-violet-100 text-violet-800 border-violet-200",
    borderClass: "border-violet-300",
    accentBarClass: "bg-violet-500",
    minimapColor: "#8b5cf6",
  },
  dataset: {
    label: "Dataset",
    Icon: Database,
    badgeClass: "bg-emerald-100 text-emerald-800 border-emerald-200",
    borderClass: "border-emerald-300",
    accentBarClass: "bg-emerald-500",
    minimapColor: "#10b981",
  },
  metric: {
    label: "Metric",
    Icon: BarChart3,
    badgeClass: "bg-cyan-100 text-cyan-800 border-cyan-200",
    borderClass: "border-cyan-300",
    accentBarClass: "bg-cyan-500",
    minimapColor: "#06b6d4",
  },
  limitation: {
    label: "Limitation",
    Icon: ShieldAlert,
    badgeClass: "bg-rose-100 text-rose-800 border-rose-200",
    borderClass: "border-rose-300",
    accentBarClass: "bg-rose-500",
    minimapColor: "#f43f5e",
  },
};

export function PaperNodeCard({
  data,
  selected,
  sourcePosition = Position.Bottom,
  targetPosition = Position.Top,
}: NodeProps<PaperFlowNode>) {
  const { paperNode, isSelected } = data;
  const theme = NODE_TYPE_THEMES[paperNode.type];
  const { Icon } = theme;
  const active = isSelected || Boolean(selected);

  return (
    <div
      className={[
        "relative w-[264px] overflow-hidden rounded-xl border bg-white text-left shadow-sm transition-shadow",
        theme.borderClass,
        paperNode.type === "methodology" ? "shadow-md" : "shadow-sm",
        active
          ? "ring-2 ring-indigo-500 ring-offset-2 shadow-lg"
          : "hover:shadow-md",
      ].join(" ")}
    >
      <div className={`h-1 w-full ${theme.accentBarClass}`} />

      <Handle
        type="target"
        position={targetPosition}
        className="!h-2.5 !w-2.5 !border-2 !border-white !bg-slate-400"
      />

      <div className="space-y-2 p-3">
        <div className="flex items-center justify-between gap-2">
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${theme.badgeClass}`}
          >
            <Icon className="h-3 w-3 shrink-0" aria-hidden="true" />
            {theme.label}
          </span>

          <div className="flex items-center gap-1.5 text-[11px] font-medium text-slate-500">
            {paperNode.quote_verified && (
              <span
                className="inline-flex items-center gap-0.5 rounded-full bg-emerald-50 px-1.5 py-0.5 text-emerald-700"
                title="Source quote verified against extracted PDF text"
              >
                <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                Verified
              </span>
            )}
            {paperNode.page_number !== null && (
              <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                p. {paperNode.page_number}
              </span>
            )}
          </div>
        </div>

        <h3 className="line-clamp-1 text-sm font-semibold leading-snug text-slate-900">
          {paperNode.label}
        </h3>

        <p className="line-clamp-2 text-xs leading-relaxed text-slate-600">
          {paperNode.summary}
        </p>
      </div>

      <Handle
        type="source"
        position={sourcePosition}
        className="!h-2.5 !w-2.5 !border-2 !border-white !bg-slate-400"
      />
    </div>
  );
}
