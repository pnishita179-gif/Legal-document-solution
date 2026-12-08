import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function fmtDate(v?: string | null, withTime = false) {
  if (!v) return "—";
  const d = new Date(v.length === 10 ? `${v}T00:00:00` : v);
  if (Number.isNaN(d.getTime())) return v;
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric", ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}) });
}

export function relTime(v?: string | null) {
  if (!v) return "";
  const s = (Date.now() - new Date(v).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)}d ago`;
  return fmtDate(v);
}

export function titleCase(s?: string | null) {
  return (s ?? "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function fileSize(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export const CATEGORY_LABELS: Record<string, string> = {
  quality_gmp: "Quality & GMP", recall: "Product Recall", pharmacovigilance: "Pharmacovigilance", batch_release: "Batch Release",
  change_control: "Change Control", regulatory: "Regulatory & Licences", anti_bribery: "Anti-bribery & UCPMP",
  payment: "Payment Terms", termination: "Termination", term_renewal: "Term & Renewal", confidentiality: "Confidentiality",
  liability: "Limitation of Liability", indemnification: "Indemnification", dispute_resolution: "Dispute Resolution",
  governing_law: "Governing Law", force_majeure: "Force Majeure", data_protection: "Data Protection", delivery: "Delivery",
  scope: "Scope", warranties: "Warranties", intellectual_property: "Intellectual Property", insurance: "Insurance", penalties: "Penalties",
  audit: "Audit", notices: "Notices", definitions: "Definitions", general: "General", preamble: "Preamble", schedule: "Schedule", other: "Other",
};
export const catLabel = (c?: string | null) => (c ? CATEGORY_LABELS[c] ?? titleCase(c) : "—");
