import { Fragment, type ReactNode } from "react";
import {
  AlertTriangle, Archive, ArrowUpCircle, Bot, CheckCircle2, Circle, CircleDashed, CircleDot, Clock3, Cpu, FileDiff, FlaskConical,
  GitCompare, HelpCircle, Hourglass, Loader, MinusCircle, PenLine, RefreshCw, RotateCcw, ShieldAlert, Sparkles, UploadCloud, UserCheck, XCircle,
  type LucideIcon,
} from "lucide-react";
import { Badge, Tooltip } from "@/components/ui";
import type { DiffOp, RiskLevel } from "@/types";
import { cn, titleCase } from "@/utils/format";

/** Risk colour per level, shared by the meter, card edges and charts. */
export const RISK_HEX: Record<string, string> = { High: "#B4473C", Medium: "#C48B2E", Low: "#3D8B66" };
const RISK_BARS: Record<string, number> = { Low: 1, Medium: 2, High: 3 };

/**
 * Risk as a signal meter: three rising bars, filled to the level, then the level and score.
 * Reads at a glance like a trading/risk terminal, without a coloured pill.
 */
export function RiskMeter({ level, className }: { level: string | null | undefined; className?: string }) {
  const filled = level ? RISK_BARS[level] ?? 0 : 0;
  const hex = level ? RISK_HEX[level] : undefined;
  return (
    <span aria-hidden className={cn("inline-flex items-end gap-[2px]", className)}>
      {[0, 1, 2].map((i) => (
        <span key={i} className="w-[3px] rounded-[1px]" style={{ height: 5 + i * 3, background: i < filled ? hex : "#E2E6EC" }} />
      ))}
    </span>
  );
}

export function RiskBadge({ level, score }: { level: RiskLevel | string | null | undefined; score?: number | null }) {
  const hex = level ? RISK_HEX[level] : undefined;
  return (
    <span className="inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-md border border-slate-200 bg-white py-1 pl-2 pr-1 text-xs shadow-[0_1px_0_rgba(15,23,42,0.03)]"
      title={level ? `${level} risk${score != null ? ` · score ${Math.round(score)} of 100` : ""}` : "Not scored yet"}>
      <RiskMeter level={level} />
      <span className="font-semibold" style={{ color: hex ?? "#64748B" }}>{level ?? "Not scored"}</span>
      {score != null
        ? <span className="rounded bg-slate-100 px-1.5 py-px font-mono text-[11px] font-semibold tabular-nums text-slate-600">{Math.round(score)}</span>
        : <span className="pr-1" />}
    </span>
  );
}

export type Tone = "neutral" | "blue" | "green" | "amber" | "red" | "purple";
export const TONE_HEX: Record<Tone, string> = { neutral: "#94A3B8", blue: "#3B6596", green: "#3D8B66", amber: "#C48B2E", red: "#B4473C", purple: "#6B5A8E" };
const STATUS: Record<string, [Tone, LucideIcon]> = {
  uploaded: ["neutral", UploadCloud], processing: ["blue", Loader], ai_review_completed: ["purple", Sparkles],
  assigned_for_legal_review: ["blue", UserCheck], under_review: ["blue", Clock3], changes_requested: ["amber", PenLine],
  revised_version_uploaded: ["purple", FileDiff], re_analysis: ["purple", RefreshCw], awaiting_approval: ["amber", Hourglass],
  approved: ["green", CheckCircle2], rejected: ["red", XCircle], archived: ["neutral", Archive], processing_failed: ["red", AlertTriangle],
  queued: ["neutral", CircleDashed], extracting: ["blue", Loader], ocr_processing: ["blue", Loader], analyzing: ["blue", Loader],
  completed: ["green", CheckCircle2], failed: ["red", AlertTriangle], pending: ["neutral", CircleDashed], in_progress: ["blue", Clock3],
  reassigned: ["neutral", UserCheck], open: ["neutral", Circle], accepted: ["blue", CheckCircle2], dismissed: ["neutral", MinusCircle],
  modified: ["purple", PenLine], escalated: ["red", ArrowUpCircle], present: ["green", CheckCircle2], missing: ["red", XCircle],
  incomplete: ["amber", CircleDot], deviated: ["amber", AlertTriangle], requires_verification: ["purple", HelpCircle],
};

/** Status as icon + text on a light neutral chip: the icon carries the colour, the text stays calm. */
export function StatusChip({ tone, Icon, children }: { tone: Tone; Icon: LucideIcon; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-slate-200 bg-slate-50 py-0.5 pl-1.5 pr-2.5 text-xs font-medium text-slate-700">
      <Icon aria-hidden className="h-3.5 w-3.5 shrink-0" style={{ color: TONE_HEX[tone] }} strokeWidth={2.25} />
      {children}
    </span>
  );
}
export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const [tone, Icon] = STATUS[status] ?? (["neutral", Circle] as [Tone, LucideIcon]);
  return <StatusChip tone={tone} Icon={Icon}>{label ?? titleCase(status)}</StatusChip>;
}

const RES: Record<string, [Tone, LucideIcon]> = {
  Addressed: ["green", CheckCircle2], "Partially Addressed": ["amber", CircleDot], Unresolved: ["red", XCircle],
  Reopened: ["red", RotateCcw], "Conflicting Feedback": ["purple", GitCompare], "Requires Verification": ["blue", HelpCircle],
};
export function ResolutionBadge({ status }: { status: string }) {
  const [tone, Icon] = RES[status] ?? (["neutral", Circle] as [Tone, LucideIcon]);
  return <StatusChip tone={tone} Icon={Icon}>{status}</StatusChip>;
}

/** Labels where an AI-dependent result came from. Demo output is never presented as watsonx output. */
export function ModeBadge({ mode, className }: { mode?: string | null; className?: string }) {
  if (!mode) return null;
  const map: Record<string, { label: string; tone: "blue" | "amber" | "neutral" | "red"; icon: ReactNode; tip: string }> = {
    watsonx: { label: "watsonx.ai", tone: "blue", icon: <Bot className="h-3 w-3" />, tip: "Generated by IBM watsonx.ai and validated against the source text." },
    demo: { label: "Demo mode", tone: "amber", icon: <FlaskConical className="h-3 w-3" />, tip: "watsonx.ai is not configured. Deterministic demo logic produced this output." },
    fallback: { label: "AI fallback", tone: "red", icon: <ShieldAlert className="h-3 w-3" />, tip: "watsonx.ai failed; deterministic output is shown instead." },
    deterministic: { label: "Rule-based", tone: "neutral", icon: <Cpu className="h-3 w-3" />, tip: "Deterministic analysis (no language model)." },
    database: { label: "Database query", tone: "neutral", icon: <Cpu className="h-3 w-3" />, tip: "Answered from permission-filtered structured data." },
  };
  const m = map[mode] ?? map.deterministic;
  return <Tooltip content={m.tip}><span><Badge tone={m.tone} dot={false} className={className}>{m.icon}{m.label}</Badge></span></Tooltip>;
}

export function Disclaimer({ children }: { children?: ReactNode }) {
  return (
    <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
      {children ?? "AI-generated findings are proposals for legal review, not legal conclusions. Verify against the source text."}
    </p>
  );
}

export function DiffText({ ops, side }: { ops: DiffOp[]; side: "base" | "target" | "inline" }) {
  return (
    <span className="whitespace-pre-wrap">
      {ops.map((o, i) => {
        if (o.op === "equal") return <Fragment key={i}>{o.text}</Fragment>;
        if (o.op === "delete" && side !== "target") return <span key={i} className="del">{o.text}</span>;
        if (o.op === "insert" && side !== "base") return <span key={i} className="ins">{o.text}</span>;
        return null;
      })}
    </span>
  );
}

/** Minimal, safe Markdown renderer (bold, italics, lists, quotes, citations). No raw HTML. */
export function Markdown({ text, className }: { text: string; className?: string }) {
  const inline = (s: string, k: string) => {
    const parts = s.split(/(\*\*[^*]+\*\*|_[^_]+_|\[\d+\])/g);
    return parts.map((p, i) => {
      if (/^\*\*[^*]+\*\*$/.test(p)) return <strong key={`${k}-${i}`}>{p.slice(2, -2)}</strong>;
      if (/^_[^_]+_$/.test(p)) return <em key={`${k}-${i}`} className="text-slate-500">{p.slice(1, -1)}</em>;
      if (/^\[\d+\]$/.test(p)) return <sup key={`${k}-${i}`} className="ml-0.5 rounded bg-primary-soft px-1 text-[0.625rem] font-semibold text-primary">{p.slice(1, -1)}</sup>;
      return <Fragment key={`${k}-${i}`}>{p}</Fragment>;
    });
  };
  const lines = text.split("\n");
  const out: ReactNode[] = [];
  let list: string[] = [];
  const flush = () => {
    if (list.length) out.push(<ul key={`ul-${out.length}`} className="my-1 list-disc space-y-0.5 pl-5">{list.map((l, i) => <li key={i}>{inline(l, `li${i}`)}</li>)}</ul>);
    list = [];
  };
  lines.forEach((l, i) => {
    if (/^\s*[-*] /.test(l)) { list.push(l.replace(/^\s*[-*] /, "")); return; }
    flush();
    if (l.startsWith("> ")) out.push(<blockquote key={i} className="my-1 border-l-2 border-slate-300 pl-3 text-slate-600">{inline(l.slice(2), `q${i}`)}</blockquote>);
    else if (l.trim()) out.push(<p key={i} className="my-1">{inline(l, `p${i}`)}</p>);
  });
  flush();
  return <div className={cn("text-sm leading-relaxed", className)}>{out}</div>;
}

export function Confidence({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const tone = pct >= 80 ? "bg-risk-low" : pct >= 55 ? "bg-risk-medium" : "bg-slate-400";
  return (
    <div className="flex items-center gap-2" title={`${pct}% confidence`}>
      <div className="h-1.5 w-14 overflow-hidden rounded-full bg-slate-100"><div className={cn("h-full", tone)} style={{ width: `${pct}%` }} /></div>
      <span className="text-xs tabular-nums text-slate-500">{pct}%</span>
    </div>
  );
}
