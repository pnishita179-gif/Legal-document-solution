import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3, CalendarClock, ClipboardCheck, Eye, FileDown, FileSearch, FileSpreadsheet, FileStack, FileWarning, GitCompare, Info,
  ListChecks, MessageSquareText, ScrollText, ShieldAlert, Sparkles, Stamp, type LucideIcon,
} from "lucide-react";
import { toast } from "sonner";
import { Button, Card, Dialog, Field, Input, PageHeader } from "@/components/ui";
import { api, downloadFile } from "@/services/api";
import { AgreementPicker } from "@/components/common/AgreementPicker";
import { ResolutionBadge, RiskBadge, StatusBadge, StatusChip } from "@/components/common/domain";
import { cn } from "@/utils/format";

interface Report { title: string; subtitle: string; disclaimer: string; sections: { heading: string; paragraphs: string[]; table: { columns: string[]; rows: unknown[][] } | null }[] }

/** Icon and one-line purpose per report, so the list reads as a catalogue rather than a list of names. */
const META: Record<string, { icon: LucideIcon; blurb: string }> = {
  consolidated: { icon: FileStack, blurb: "Every section below in one document: the full AI legal review." },
  summary: { icon: ScrollText, blurb: "Parties, purpose, term, value and key commercial terms." },
  risk: { icon: ShieldAlert, blurb: "Each risk found, its severity, the clause and the review decision." },
  missing_clauses: { icon: FileWarning, blurb: "Standard clauses that are absent or incomplete." },
  comparison: { icon: GitCompare, blurb: "What changed between the two latest versions." },
  comments: { icon: MessageSquareText, blurb: "All reviewer comments, with author and clause." },
  resolution: { icon: ClipboardCheck, blurb: "Whether each reviewer comment was addressed in the revision." },
  template_deviation: { icon: FileSearch, blurb: "Where the contract departs from the approved template." },
  approval_history: { icon: Stamp, blurb: "Who reviewed and approved it, and when." },
  contract_expiry: { icon: CalendarClock, blurb: "Contracts expiring within the horizon, with notice dates." },
  department_performance: { icon: BarChart3, blurb: "Volume, risk and turnaround per department." },
};
const RISK_VALUES = new Set(["High", "Medium", "Low"]);
const RESOLUTION_VALUES = new Set(["Addressed", "Partially Addressed", "Unresolved", "Reopened", "Conflicting Feedback", "Requires Verification"]);

const STATUS_LABELS = new Set(["Uploaded", "Processing", "AI Review Completed", "Assigned For Legal Review", "Under Review", "Changes Requested",
  "Revised Version Uploaded", "Re Analysis", "Awaiting Approval", "Approved", "Rejected", "Archived"]);

function Cell({ v }: { v: unknown }) {
  const s = v == null || v === "" ? "—" : String(v);
  const scored = /^([\d.]+) \((High|Medium|Low)\)$/.exec(s);
  if (scored) return <RiskBadge level={scored[2]} score={Number(scored[1])} />;
  if (RISK_VALUES.has(s)) return <RiskBadge level={s} />;
  if (STATUS_LABELS.has(s)) return <StatusBadge status={s.toLowerCase().replace(/ /g, "_")} label={s} />;
  if (RESOLUTION_VALUES.has(s)) return <ResolutionBadge status={s} />;
  return <>{s}</>;
}

export default function Reports() {
  const types = useQuery({ queryKey: ["report-types"], queryFn: () => api.get<{ agreement: { key: string; title: string }[]; portfolio: { key: string; title: string }[] }>("/reports") });
  const [agreementId, setAgreementId] = useState("");
  const [days, setDays] = useState(90);
  const [preview, setPreview] = useState<Report | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const path = (k: string, portfolio: boolean) => `/reports/${k}?${portfolio ? `days=${days}` : `agreement_id=${agreementId}`}`;
  const act = async (k: string, portfolio: boolean, format: "json" | "pdf" | "xlsx") => {
    if (!portfolio && !agreementId) return toast.error("Select an agreement first");
    setBusy(`${k}-${format}`);
    try {
      if (format === "json") setPreview(await api.get<Report>(path(k, portfolio)));
      else await downloadFile(`${path(k, portfolio)}&format=${format}`, `${k}.${format}`);
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(null); }
  };

  const Row = ({ k, title, portfolio, featured }: { k: string; title: string; portfolio: boolean; featured?: boolean }) => {
    const m = META[k] ?? { icon: ListChecks, blurb: "" };
    const locked = !portfolio && !agreementId;
    return (
      <li className={cn("group flex items-center gap-4 px-5 py-3.5 transition-colors hover:bg-slate-50/70", featured && "bg-[#F6F8FB]")}>
        <span className={cn("flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border",
          featured ? "border-[#C9D6E6] bg-[#EDF2F8] text-[#244A75]" : "border-slate-200 bg-white text-slate-500 group-hover:border-primary/30 group-hover:text-primary")}>
          <m.icon className="h-4 w-4" strokeWidth={2} />
        </span>
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-slate-900">
            {title}{featured && <StatusChip tone="blue" Icon={Sparkles}>All-in-one</StatusChip>}
          </p>
          {m.blurb && <p className="mt-0.5 text-xs text-slate-500">{m.blurb}</p>}
        </div>
        <div className={cn("flex shrink-0 items-center gap-1.5", locked && "opacity-50")}>
          <Button size="sm" variant="ghost" loading={busy === `${k}-json`} onClick={() => act(k, portfolio, "json")} title="Preview"><Eye /> Preview</Button>
          <span className="inline-flex overflow-hidden rounded-md border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <button type="button" disabled={busy === `${k}-pdf`} onClick={() => act(k, portfolio, "pdf")}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-[#8E2F25] disabled:opacity-50">
              <FileDown className="h-3.5 w-3.5" />PDF
            </button>
            <span className="w-px bg-slate-200" />
            <button type="button" disabled={busy === `${k}-xlsx`} onClick={() => act(k, portfolio, "xlsx")}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-[#2B6A4B] disabled:opacity-50">
              <FileSpreadsheet className="h-3.5 w-3.5" />Excel
            </button>
          </span>
        </div>
      </li>
    );
  };

  const Panel = ({ title, sub, icon: Icon, children, control }: { title: string; sub: string; icon: LucideIcon; children: React.ReactNode; control: React.ReactNode }) => (
    <Card className="h-fit overflow-hidden">
      <div className="flex items-start gap-3 border-b border-slate-100 px-5 py-4">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-white"><Icon className="h-4 w-4" /></span>
        <div><h2 className="text-[1rem] font-semibold text-slate-900">{title}</h2><p className="text-[0.8125rem] text-slate-500">{sub}</p></div>
      </div>
      <div className="border-b border-slate-100 bg-slate-50/60 px-5 py-4">{control}</div>
      <ul className="divide-y divide-slate-100">{children}</ul>
    </Card>
  );

  return (
    <div className="mx-auto max-w-[96rem] p-4 sm:p-6">
      <PageHeader title="Reports" description="Download a report for one contract, or for all contracts, as PDF or Excel. Anything produced by the AI is labelled and shows where it came from." />
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <div>
          <Panel title="Agreement reports" sub="For one contract: choose it first, then pick a report." icon={ScrollText}
            control={<Field label="Agreement"><AgreementPicker value={agreementId} onChange={setAgreementId} /></Field>}>
            {types.data?.agreement.map((t) => <Row key={t.key} k={t.key} title={t.title} portfolio={false} featured={t.key === "consolidated"} />)}
          </Panel>
        </div>
        <div>
          <Panel title="Portfolio reports" sub="Across every contract you can access." icon={BarChart3}
            control={<Field label="Expiry horizon (days)"><Input type="number" min={1} max={730} value={days} onChange={(e) => setDays(Number(e.target.value))} /></Field>}>
            {types.data?.portfolio.map((t) => <Row key={t.key} k={t.key} title={t.title} portfolio />)}
          </Panel>
        </div>
      </div>

      <Dialog open={!!preview} onOpenChange={(o) => !o && setPreview(null)} title={preview?.title ?? ""} description={preview?.subtitle} size="xl">
        <p className="mb-5 flex items-start gap-2 rounded-md border border-[#EAD7B0] bg-[#FBF4E6] px-3 py-2 text-xs text-[#7A5512]">
          <Info className="mt-px h-3.5 w-3.5 shrink-0" />{preview?.disclaimer}
        </p>
        {preview?.sections.map((s, i) => (
          <section key={i} className="mb-6">
            <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <span className="flex h-5 w-5 items-center justify-center rounded bg-slate-100 text-[0.6875rem] font-semibold tabular-nums text-slate-600">{i + 1}</span>
              {s.heading}
              {s.table && <span className="text-xs font-normal text-slate-400">· {s.table.rows.length} row{s.table.rows.length === 1 ? "" : "s"}</span>}
            </h3>
            {s.paragraphs.map((p, j) => <p key={j} className="mb-1 text-[0.8125rem] leading-relaxed text-slate-700">{p}</p>)}
            {s.table && (s.table.rows.length === 0 ? <p className="text-xs italic text-slate-400">No records.</p> : (
              <div className="overflow-x-auto rounded-md border border-slate-200">
                <table className="w-full text-xs">
                  <thead><tr className="border-b border-slate-200 bg-slate-50 text-left text-[0.6875rem] uppercase tracking-wide text-slate-500">
                    {s.table.columns.map((c) => <th key={c} className="px-3 py-2 font-semibold">{c}</th>)}
                  </tr></thead>
                  <tbody className="divide-y divide-slate-100">
                    {s.table.rows.map((r, j) => <tr key={j} className="align-top hover:bg-slate-50/60">{r.map((c, k) => <td key={k} className="px-3 py-2 text-slate-700"><Cell v={c} /></td>)}</tr>)}
                  </tbody>
                </table>
              </div>))}
          </section>))}
      </Dialog>
    </div>
  );
}
