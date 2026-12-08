import { type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Bot, ChevronRight, FilePlus2, Upload } from "lucide-react";
import { Button, Card, ErrorState, Skeleton } from "@/components/ui";
import { api } from "@/services/api";
import { useAuth } from "@/services/auth";
import { cn, fmtDate, relTime } from "@/utils/format";

type FocusKind = "approve" | "failed" | "risk" | "renew" | "review";
interface Focus { kind: FocusKind; agreement_id: string; title: string; counterparty: string | null; code: string; detail: string; date: string | null }
interface Deadline { kind: "expiry" | "notice" | "renewal" | "review"; date: string; verified: boolean; agreement_id: string; title: string; counterparty: string | null; who?: string }
interface Dash {
  kpis: Record<string, number | null>;
  status_distribution: { status: string; count: number }[];
  risk_distribution: { level: string; count: number }[];
  activity: { at: string; actor: string | null; action: string; agreement_id: string | null; agreement_title: string | null }[];
  focus: Focus[];
  risk_matrix: { family: string; High: number; Medium: number; Low: number; "Not scored": number }[];
  deadlines: Deadline[];
  generated_at: string;
}

/* ── vocabulary ─────────────────────────────────────────────────────── */
const FOCUS: Record<FocusKind, { label: string; priority: "High" | "Medium"; action: string }> = {
  approve: { label: "Approval decision", priority: "High", action: "Review & decide" },
  failed: { label: "Processing failed", priority: "High", action: "Resolve" },
  risk: { label: "High-risk terms", priority: "High", action: "Review risks" },
  renew: { label: "Renewal due", priority: "Medium", action: "Plan renewal" },
  review: { label: "Review overdue", priority: "Medium", action: "Open review" },
};
const DEADLINE: Record<Deadline["kind"], string> = { expiry: "Expiry", notice: "Notice deadline", renewal: "Renewal", review: "Review due" };
const STAGES = [
  { label: "Intake & AI analysis", statuses: ["uploaded", "processing", "ai_review_completed"] },
  { label: "Legal review", statuses: ["assigned_for_legal_review", "under_review", "re_analysis", "revised_version_uploaded"] },
  { label: "Changes requested", statuses: ["changes_requested"] },
  { label: "Awaiting approval", statuses: ["awaiting_approval"] },
  { label: "Approved", statuses: ["approved"] },
];
const RISK = [
  { key: "High", color: "#C2362B" }, { key: "Medium", color: "#D99A1E" }, { key: "Low", color: "#2E8B64" }, { key: "Not scored", color: "#C3CBD6" },
] as const;
const ACTIONS: Record<string, string> = {
  "document.upload": "uploaded a document for", "agreement.drafted": "drafted", "agreement.updated": "updated details of",
  "agreement.linked": "linked a document to", "agreement.unlinked": "unlinked a document from", "agreement.archived": "archived",
  "comment.created": "commented on", "comment.replied": "replied on", "comment_resolution.override": "verified a comment check on",
  "comment_resolution.rerun": "re-ran the comment check on", "comparison.run": "compared versions of", "review.assigned": "assigned a review for",
  "review.reassigned": "reassigned the review of", "review.assignment_updated": "updated the review of", "risk.manual_added": "added a risk to",
  "metadata.verified": "verified key dates of", "ai.reanalysis_requested": "requested re-analysis of", "ai.summary_regenerated": "refreshed the summary of",
  "report.exported": "exported a report for", "processing.retry": "retried processing of", "ai.analysis_completed": "completed analysis of", "ai.analysis_failed": "could not analyse",
};

const DAY = 86_400_000;
const daysFrom = (s: string) => {
  const d = new Date(s.length <= 10 ? `${s}T00:00:00` : s); d.setHours(0, 0, 0, 0);
  const t = new Date(); t.setHours(0, 0, 0, 0);
  return Math.round((d.getTime() - t.getTime()) / DAY);
};
const pct = (n: number, d: number) => (d ? Math.round((n / d) * 100) : 0);

/* ── building blocks ────────────────────────────────────────────────── */
function Section({ title, sub, action, children, className, flush }: { title: string; sub?: string; action?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  return (
    <Card className={cn("flex flex-col overflow-hidden", className)}>
      <div className="flex items-center justify-between gap-4 border-b border-slate-100 px-6 py-4">
        <div className="min-w-0">
          <h2 className="text-[1rem] font-semibold text-slate-900">{title}</h2>
          {sub && <p className="mt-0.5 truncate text-[0.8125rem] text-slate-500">{sub}</p>}
        </div>
        {action}
      </div>
      <div className={cn("flex flex-1 flex-col", !flush && "p-6")}>{children}</div>
    </Card>
  );
}
function LinkBtn({ children, onClick }: { children: ReactNode; onClick: () => void }) {
  return (
    <button onClick={onClick} className="inline-flex shrink-0 items-center gap-1 text-[0.8125rem] font-semibold text-primary hover:text-primary-hover hover:underline">
      {children}<ChevronRight className="h-3.5 w-3.5" />
    </button>
  );
}
function Pill({ tone, children }: { tone: "red" | "amber" | "green" | "blue" | "slate"; children: ReactNode }) {
  const t = {
    red: "bg-red-50 text-red-700 ring-red-200", amber: "bg-amber-50 text-amber-800 ring-amber-200", green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    blue: "bg-primary-soft text-primary ring-blue-200", slate: "bg-slate-50 text-slate-600 ring-slate-200",
  }[tone];
  return <span className={cn("inline-flex items-center whitespace-nowrap rounded px-2 py-0.5 text-xs font-medium ring-1 ring-inset", t)}>{children}</span>;
}

/* ── page ───────────────────────────────────────────────────────────── */
export default function Dashboard() {
  const nav = useNavigate();
  const { user, can } = useAuth();
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dash>("/dashboard") });
  const d = q.data;

  return (
    <div className="mx-auto max-w-[104rem] space-y-6 p-5 sm:p-8">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-6">
        <div>
          <p className="text-[0.8125rem] font-medium text-slate-500">Legal · Contract portfolio</p>
          <h1 className="mt-1 text-[1.75rem] font-semibold text-slate-900">Dashboard</h1>
          <p className="mt-1 text-sm text-slate-500">
            Welcome, {user?.full_name}. Figures cover all contracts you can access{d && <> · updated {new Date(d.generated_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</>}.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {can("assistant.use") && <Button variant="secondary" onClick={() => nav("/assistant")}><Bot /> Ask the assistant</Button>}
          {can("agreements.create") && <Button variant="secondary" onClick={() => nav("/create")}><FilePlus2 /> Create document</Button>}
          {can("agreements.create") && <Button onClick={() => nav("/upload")}><Upload /> Upload contract</Button>}
        </div>
      </header>

      {q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : !d ? <Loading /> : (
        <>
          <KpiStrip d={d} />
          <div className="grid gap-6 xl:grid-cols-12">
            <Pipeline d={d} className="xl:col-span-7 2xl:col-span-8" />
            <RiskProfile d={d} className="xl:col-span-5 2xl:col-span-4" />
          </div>
          <div className="grid gap-6 xl:grid-cols-12">
            <ActionItems items={d.focus} className="xl:col-span-8" />
            <Deadlines items={d.deadlines} className="xl:col-span-4" />
          </div>
          <div className="grid gap-6 xl:grid-cols-12">
            <RiskByFamily rows={d.risk_matrix} className="xl:col-span-7" />
            <Activity items={d.activity} className="xl:col-span-5" />
          </div>
        </>
      )}
    </div>
  );
}

/* ── KPI strip ──────────────────────────────────────────────────────── */
function KpiStrip({ d }: { d: Dash }) {
  const nav = useNavigate();
  const k = d.kpis;
  const total = k.total_agreements ?? 0;
  const inReview = (k.under_review ?? 0) + (k.pending_legal_reviews ?? 0);
  const notices = d.deadlines.filter((x) => x.kind === "notice" && daysFrom(x.date) >= 0).length;
  const tat = k.avg_turnaround_days;
  const items: { label: string; value: ReactNode; note: ReactNode; to: string; alert?: boolean }[] = [
    { label: "Active contracts", value: total, note: `${k.approved ?? 0} approved · ${pct(k.approved ?? 0, total)}%`, to: "/agreements" },
    { label: "In legal review", value: inReview, note: `${k.pending_legal_reviews ?? 0} not yet started`, to: "/agreements?status=assigned_for_legal_review,under_review,ai_review_completed" },
    { label: "Awaiting approval", value: k.awaiting_approval ?? 0, note: "Decision required", to: "/agreements?status=awaiting_approval", alert: (k.awaiting_approval ?? 0) > 0 },
    { label: "High-risk contracts", value: k.high_risk ?? 0, note: `${pct(k.high_risk ?? 0, total)}% of portfolio`, to: "/agreements?risk_level=High", alert: (k.high_risk ?? 0) > 0 },
    { label: "Expiring in 60 days", value: k.expiring_soon ?? 0, note: `${notices} notice deadline${notices === 1 ? "" : "s"} in 90 days`, to: "/calendar" },
    { label: "Avg. turnaround", value: tat == null ? "—" : tat < 1 ? "< 1" : tat, note: "Days from upload to approval", to: "/reports" },
  ];
  return (
    <Card className="grid grid-cols-2 divide-slate-100 overflow-hidden md:grid-cols-3 xl:grid-cols-6 xl:divide-x">
      {items.map((i) => (
        <button key={i.label} onClick={() => nav(i.to)} className="group border-b border-slate-100 px-6 py-5 text-left transition-colors hover:bg-slate-50 xl:border-b-0">
          <p className="flex items-center justify-between text-[0.8125rem] font-medium text-slate-500">
            {i.label}<ArrowUpRight className="h-3.5 w-3.5 text-slate-300 transition-colors group-hover:text-primary" />
          </p>
          <p className="mt-2 text-[2rem] font-semibold leading-none tabular-nums text-slate-900">{i.value}</p>
          <p className={cn("mt-2 flex items-center gap-1.5 text-xs", i.alert ? "font-medium text-red-700" : "text-slate-500")}>
            {i.alert && <span className="h-1.5 w-1.5 rounded-full bg-red-600" />}{i.note}
          </p>
        </button>
      ))}
    </Card>
  );
}

/* ── review pipeline ────────────────────────────────────────────────── */
function Pipeline({ d, className }: { d: Dash; className?: string }) {
  const nav = useNavigate();
  const by = Object.fromEntries(d.status_distribution.map((s) => [s.status, s.count]));
  const stages = STAGES.map((s) => ({ ...s, count: s.statuses.reduce((n, st) => n + (by[st] ?? 0), 0) }));
  const total = stages.reduce((n, s) => n + s.count, 0);
  const COLORS = ["#A9BCD3", "#5F87B4", "#D99A1E", "#14548F", "#2BB3A3"];
  const go = (s: typeof stages[number]) => nav(`/agreements?status=${s.statuses.join(",")}`);
  return (
    <Section className={className} title="Review pipeline" sub="Where each contract sits in the review workflow"
      action={<LinkBtn onClick={() => nav("/agreements")}>All agreements</LinkBtn>}>
      {/* one thin bar showing the share of contracts in each step */}
      <div className="flex h-2 overflow-hidden rounded-full bg-slate-100">
        {stages.map((s, i) => s.count > 0 && <div key={s.label} title={`${s.label}: ${s.count}`} style={{ flexGrow: s.count, background: COLORS[i] }} className="border-r-2 border-white last:border-0" />)}
      </div>
      {/* the five steps, left to right */}
      <div className="mb-6 mt-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
        {stages.map((s, i) => (
          <button key={s.label} onClick={() => go(s)}
            className="group relative rounded-lg border border-slate-200 bg-white px-4 py-3.5 text-left transition-colors hover:border-primary/40 hover:bg-slate-50">
            <span className="absolute inset-x-0 top-0 h-[3px] rounded-t-lg" style={{ background: COLORS[i] }} />
            <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-slate-400">Step {i + 1}</p>
            <p className="mt-0.5 min-h-[2.2em] text-[0.8125rem] font-medium leading-snug text-slate-700 group-hover:text-primary">{s.label}</p>
            <p className="mt-2 flex items-baseline gap-1.5">
              <span className="text-[1.625rem] font-semibold leading-none tabular-nums text-slate-900">{s.count}</span>
              <span className="text-xs tabular-nums text-slate-400">{pct(s.count, total)}%</span>
            </p>
          </button>
        ))}
      </div>
      <div className="mt-auto grid grid-cols-3 gap-4 border-t border-slate-100 pt-5 text-sm">
        <Stat label="In workflow" value={total} />
        <Stat label="Open reviewer comments" value={d.kpis.unresolved_comments ?? 0} />
        <Stat label="Completion rate" value={`${pct(stages[4].count, total)}%`} />
      </div>
    </Section>
  );
}
function Stat({ label, value }: { label: string; value: ReactNode }) {
  return <div><p className="text-xs text-slate-500">{label}</p><p className="mt-0.5 text-lg font-semibold tabular-nums text-slate-900">{value}</p></div>;
}

/* ── risk profile (donut) ───────────────────────────────────────────── */
function RiskProfile({ d, className }: { d: Dash; className?: string }) {
  const nav = useNavigate();
  const c = Object.fromEntries(d.risk_distribution.map((r) => [r.level, r.count])) as Record<string, number>;
  const total = RISK.reduce((n, r) => n + (c[r.key] ?? 0), 0);
  const R = 52, C = 2 * Math.PI * R;
  let off = 0;
  return (
    <Section className={className} title="Risk profile" sub="AI risk rating per contract"
      action={<LinkBtn onClick={() => nav("/review/risks")}>Risk register</LinkBtn>}>
      <div className="my-auto flex flex-col items-center gap-6 sm:flex-row">
        <div className="relative h-36 w-36 shrink-0 2xl:h-40 2xl:w-40">
          <svg viewBox="0 0 128 128" className="h-full w-full -rotate-90">
            <circle cx="64" cy="64" r={R} fill="none" stroke="#EEF1F5" strokeWidth="14" />
            {total > 0 && RISK.map((r) => {
              const v = c[r.key] ?? 0;
              if (!v) return null;
              const len = (v / total) * C;
              const el = <circle key={r.key} cx="64" cy="64" r={R} fill="none" stroke={r.color} strokeWidth="14" strokeDasharray={`${len} ${C - len}`} strokeDashoffset={-off} />;
              off += len;
              return el;
            })}
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-[1.75rem] font-semibold leading-none tabular-nums text-slate-900">{total}</span>
            <span className="mt-1 text-xs text-slate-500">contracts</span>
          </div>
        </div>
        <table className="w-full text-sm">
          <tbody>
            {RISK.map((r) => (
              <tr key={r.key} className={cn("border-b border-slate-100 last:border-0", r.key !== "Not scored" && "cursor-pointer hover:bg-slate-50")}
                onClick={() => r.key !== "Not scored" && nav(`/agreements?risk_level=${r.key}`)}>
                <td className="py-2.5"><span className="inline-flex items-center gap-2 text-slate-700"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: r.color }} />{r.key}</span></td>
                <td className="py-2.5 text-right font-semibold tabular-nums text-slate-900">{c[r.key] ?? 0}</td>
                <td className="w-14 py-2.5 text-right tabular-nums text-slate-400">{pct(c[r.key] ?? 0, total)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

/* ── action items ───────────────────────────────────────────────────── */
function ActionItems({ items, className }: { items: Focus[]; className?: string }) {
  const nav = useNavigate();
  const rows = items.slice(0, 8);
  return (
    <Section className={className} flush title="Action items" sub={items.length ? `${items.length} item${items.length === 1 ? "" : "s"} require attention, ordered by priority` : "Nothing requires attention"}
      action={<LinkBtn onClick={() => nav("/tasks")}>My tasks</LinkBtn>}>
      {rows.length === 0 ? <p className="px-6 py-12 text-center text-sm text-slate-500">All contracts are on track. No approvals, risks, renewals or overdue reviews are pending.</p> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/70 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                <th className="px-6 py-2.5 font-medium">Priority</th>
                <th className="px-3 py-2.5 font-medium">Contract</th>
                <th className="px-3 py-2.5 font-medium">Item</th>
                <th className="px-3 py-2.5 font-medium">Date</th>
                <th className="w-12 px-4 py-2.5" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((i, idx) => {
                const m = FOCUS[i.kind];
                return (
                  <tr key={`${i.kind}-${i.agreement_id}-${idx}`} className="group cursor-pointer hover:bg-slate-50" onClick={() => nav(`/agreements/${i.agreement_id}`)}>
                    <td className="px-6 py-3.5"><Pill tone={m.priority === "High" ? "red" : "amber"}>{m.priority}</Pill></td>
                    <td className="max-w-[20rem] px-3 py-3.5">
                      <p className="truncate font-medium text-slate-900">{i.title}</p>
                      <p className="truncate text-xs text-slate-500">{[i.counterparty, i.code].filter(Boolean).join(" · ")}</p>
                    </td>
                    <td className="max-w-[16rem] px-3 py-3.5">
                      <p className="font-medium text-slate-700">{m.label}</p>
                      <p className="truncate text-xs text-slate-500">{i.detail}</p>
                    </td>
                    <td className="whitespace-nowrap px-3 py-3.5 tabular-nums text-slate-600">{i.date ? (i.date.length <= 10 ? fmtDate(i.date) : relTime(i.date)) : "—"}</td>
                    <td className="px-4 py-3.5 text-right">
                      <ChevronRight className="ml-auto h-4 w-4 text-slate-300 transition-colors group-hover:text-primary" aria-label={m.action} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {items.length > rows.length && <p className="border-t border-slate-100 px-6 py-3 text-xs text-slate-500">Showing {rows.length} of {items.length}. Open My tasks for the full list.</p>}
        </div>
      )}
    </Section>
  );
}

/* ── upcoming deadlines ─────────────────────────────────────────────── */
function Deadlines({ items, className }: { items: Deadline[]; className?: string }) {
  const nav = useNavigate();
  const rows = items.map((x) => ({ ...x, left: daysFrom(x.date) }));
  const overdue = rows.filter((r) => r.left < 0).length;
  const shown = [...rows.filter((r) => r.left < 0).slice(-2), ...rows.filter((r) => r.left >= 0)].slice(0, 7);
  return (
    <Section className={className} flush title="Upcoming deadlines" sub={`Next 90 days${overdue ? ` · ${overdue} overdue` : ""}`}
      action={<LinkBtn onClick={() => nav("/calendar")}>Calendar</LinkBtn>}>
      {shown.length === 0 ? <p className="px-6 py-12 text-center text-sm text-slate-500">No deadlines in the next 90 days.</p> : (
        <ul className="divide-y divide-slate-100">
          {shown.map((r, i) => {
            const dt = new Date(`${r.date.slice(0, 10)}T00:00:00`);
            return (
              <li key={i}>
                <button onClick={() => nav(`/agreements/${r.agreement_id}`)} className="flex w-full items-center gap-4 px-6 py-3 text-left hover:bg-slate-50">
                  <span className={cn("flex w-12 shrink-0 flex-col items-center rounded-md border py-1", r.left < 0 ? "border-red-200 bg-red-50" : "border-slate-200 bg-white", !r.verified && "border-dashed")} title={r.verified ? undefined : "Date read by AI, not yet verified"}>
                    <span className={cn("text-[0.625rem] font-semibold uppercase", r.left < 0 ? "text-red-600" : "text-slate-500")}>{dt.toLocaleDateString(undefined, { month: "short" })}</span>
                    <span className="text-base font-semibold leading-tight tabular-nums text-slate-900">{dt.getDate()}</span>
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium text-slate-900">{r.title}</span>
                    <span className="block truncate text-xs text-slate-500">{DEADLINE[r.kind]}{r.who ? ` · ${r.who}` : r.counterparty ? ` · ${r.counterparty}` : ""}</span>
                  </span>
                  {r.left < 0 ? <Pill tone="red">{-r.left}d overdue</Pill> : r.left === 0 ? <Pill tone="red">Today</Pill> : <Pill tone={r.left <= 30 ? "amber" : "slate"}>{r.left}d</Pill>}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Section>
  );
}

/* ── risk by document family ────────────────────────────────────────── */
function RiskByFamily({ rows, className }: { rows: Dash["risk_matrix"]; className?: string }) {
  const nav = useNavigate();
  return (
    <Section className={className} flush title="Risk by document family" sub="Distribution of risk ratings across contract categories">
      {rows.length === 0 ? <p className="px-6 py-12 text-center text-sm text-slate-500">No contracts yet.</p> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/70 text-left text-xs uppercase tracking-wide text-slate-500">
                <th className="whitespace-nowrap px-6 py-2.5 font-medium">Document family</th>
                <th className="px-3 py-2.5 text-right font-medium">Total</th>
                <th className="w-[30%] px-3 py-2.5 font-medium">Distribution</th>
                {RISK.slice(0, 3).map((r) => <th key={r.key} className="px-3 py-2.5 text-right font-medium">{r.key}</th>)}
                <th className="whitespace-nowrap px-6 py-2.5 text-right font-medium">Not scored</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => {
                const t = RISK.reduce((n, l) => n + r[l.key], 0);
                const cell = (k: typeof RISK[number]["key"], last = false) => {
                  const v = r[k];
                  const link = v > 0 && k !== "Not scored" && r.family !== "Other";
                  return (
                    <td key={k} className={cn("py-3 text-right tabular-nums", last ? "px-6" : "px-3")}>
                      {link ? <button onClick={() => nav(`/agreements?document_family=${encodeURIComponent(r.family)}&risk_level=${k}`)} className={cn("font-semibold hover:underline", k === "High" ? "text-red-700" : "text-slate-900")}>{v}</button>
                        : <span className={v ? "text-slate-700" : "text-slate-300"}>{v || "–"}</span>}
                    </td>
                  );
                };
                return (
                  <tr key={r.family} className="hover:bg-slate-50/60">
                    <td className="whitespace-nowrap px-6 py-3 font-medium text-slate-800">{r.family}</td>
                    <td className="px-3 py-3 text-right font-semibold tabular-nums text-slate-900">{t}</td>
                    <td className="px-3 py-3">
                      <div className="flex h-2.5 overflow-hidden rounded-sm bg-slate-100">
                        {RISK.map((l) => r[l.key] > 0 && <div key={l.key} title={`${l.key}: ${r[l.key]}`} style={{ width: `${(r[l.key] / t) * 100}%`, background: l.color }} />)}
                      </div>
                    </td>
                    {cell("High")}{cell("Medium")}{cell("Low")}{cell("Not scored", true)}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

/* ── activity ───────────────────────────────────────────────────────── */
function Activity({ items, className }: { items: Dash["activity"]; className?: string }) {
  const nav = useNavigate();
  const rows = items.reduce<(Dash["activity"][number] & { times: number })[]>((out, e) => {
    const p = out[out.length - 1];
    if (p && p.actor === e.actor && p.action === e.action && p.agreement_id === e.agreement_id) p.times += 1;
    else out.push({ ...e, times: 1 });
    return out;
  }, []).slice(0, 5);
  return (
    <Section className={className} flush title="Recent activity" sub="Latest actions across your contracts">
      {rows.length === 0 ? <p className="px-6 py-12 text-center text-sm text-slate-500">No activity yet.</p> : (
        <ul className="divide-y divide-slate-100">
          {rows.map((e, i) => {
            const who = e.actor || "System";
            return (
              <li key={i} className="flex gap-3 px-6 py-3">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-100 text-[0.6875rem] font-semibold text-slate-600">
                  {who.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase()}
                </span>
                <div className="min-w-0 flex-1 text-sm leading-snug">
                  <p className="truncate text-slate-600"><span className="font-medium text-slate-900">{who}</span> {ACTIONS[e.action] ?? e.action.replace(/[._]/g, " ")}</p>
                  {e.agreement_title && e.agreement_id && <button onClick={() => nav(`/agreements/${e.agreement_id}`)} className="block max-w-full truncate text-left font-medium text-primary hover:underline">{e.agreement_title}</button>}
                </div>
                <span className="shrink-0 whitespace-nowrap pt-0.5 text-xs text-slate-400">{relTime(e.at)}{e.times > 1 && ` · ×${e.times}`}</span>
              </li>
            );
          })}
        </ul>
      )}
    </Section>
  );
}

function Loading() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-32 rounded-xl" />
      <div className="grid gap-6 xl:grid-cols-12"><Skeleton className="h-80 rounded-xl xl:col-span-8" /><Skeleton className="h-80 rounded-xl xl:col-span-4" /></div>
    </div>
  );
}
