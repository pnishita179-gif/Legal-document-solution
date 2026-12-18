import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Columns3, ExternalLink, FileDown, Plus, Rows3, X } from "lucide-react";
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, Select, Skeleton } from "@/components/ui";
import { DiffText } from "@/components/common/domain";
import { AgreementPicker } from "@/components/common/AgreementPicker";
import { api, downloadFile } from "@/services/api";
import type { DiffOp } from "@/types";
import { cn, fmtDate } from "@/utils/format";

// ---------------------------------------------------------------- types (only used here)
interface Head {
  id: string; agreement_code: string; title: string; agreement_type: string; counterparty: string; status: string; version_number: number;
  risk_level: string | null; risk_score: number | null; open_risks: number; effective_date: string | null; expiry_date: string | null;
}
interface ClauseRef { id: string; clause_ref: string; title: string; text: string; paragraph_ids: string[] }
interface Playbook { status: "preferred" | "fallback" | "different" | "red_line" | "missing"; label: string; bank_title: string; red_line: string | null; fallback_approver: string | null }
interface Cell { clauses: ClauseRef[]; found_inside: boolean; key_value: string | null; playbook: Playbook | null; open_risks: { id: string; title: string; severity: string }[]; similarity: number | null; diff_ops: DiffOp[] | null }
interface ClauseRow { category: string; label: string; cells: Cell[]; differs: boolean; missing_in: string[] }
interface SummaryRow { key: string; label: string; values: string[]; differs: boolean }
interface SideBySide { agreements: Head[]; playbook_totals: Record<string, number>[]; summary_rows: SummaryRow[]; clause_rows: ClauseRow[]; stats: { clause_types: number; differ: number; missing_somewhere: number } }
interface AcrossRow { agreement: Head; clauses: ClauseRef[]; found_inside: boolean; key_value: string | null; playbook: Playbook | null }
interface Across { category: string; label: string; rows: AcrossRow[]; playbook_counts: Record<string, number>; key_values: { value: string; count: number }[] }
interface TypesOut { contracts: number; agreement_types: string[]; types: { category: string; label: string; contracts: number }[] }

const PB_TONE = { preferred: "green", fallback: "blue", different: "amber", red_line: "red", missing: "red" } as const;
const PB_SHORT: Record<string, string> = { preferred: "Preferred wording", fallback: "Approved fallback", different: "Differs from playbook", red_line: "Red line", missing: "Missing" };
const RISK_TONE: Record<string, "red" | "amber" | "green"> = { High: "red", Medium: "amber", Low: "green" };

function PlaybookBadge({ p }: { p: Playbook | null }) {
  if (!p) return null;
  const tip = [p.label, `Playbook clause: ${p.bank_title}`, p.red_line && `Red line: ${p.red_line}`, p.fallback_approver && `Fallback needs: ${p.fallback_approver}`].filter(Boolean).join("\n");
  return <Badge tone={PB_TONE[p.status]} title={tip}>{PB_SHORT[p.status]}</Badge>;
}

const openAt = (agreementId: string, clauses: ClauseRef[]) => {
  const ids = clauses.flatMap((c) => c.paragraph_ids).slice(0, 3).join(",");
  return `/agreements/${agreementId}?tab=viewer${ids ? `&para=${ids}` : ""}`;
};

// ---------------------------------------------------------------- side by side
export function CompareContracts() {
  const [params, setParams] = useSearchParams();
  const ids = (params.get("ids") ?? "").split(",").filter(Boolean);
  const [slots, setSlots] = useState<string[]>(() => (ids.length ? ids : ["", ""]));
  const [onlyDiff, setOnlyDiff] = useState(true);
  const [wording, setWording] = useState(false);
  const chosen = slots.filter(Boolean);
  const unique = [...new Set(chosen)];
  const ready = unique.length >= 2 && unique.length === chosen.length;

  const setSlot = (i: number, v: string) => {
    const n = [...slots]; n[i] = v; setSlots(n);
    const sel = n.filter(Boolean);
    const p = new URLSearchParams(params); if (sel.length) p.set("ids", sel.join(",")); else p.delete("ids"); setParams(p, { replace: true });
  };
  const removeSlot = (i: number) => {
    const n = slots.filter((_, j) => j !== i); while (n.length < 2) n.push("");
    setSlots(n); const p = new URLSearchParams(params); p.set("ids", n.filter(Boolean).join(",")); setParams(p, { replace: true });
  };

  const qs = unique.map((x) => `ids=${x}`).join("&");
  const q = useQuery({ queryKey: ["cross-comparison", qs], enabled: ready, queryFn: () => api.get<SideBySide>(`/cross-comparison?${qs}`) });
  const d = q.data;
  const n = d?.agreements.length ?? 0;
  const grid = { gridTemplateColumns: `12rem repeat(${n}, minmax(16rem, 1fr))` };
  const clauseRows = (d?.clause_rows ?? []).filter((r) => !onlyDiff || r.differs);
  const summaryRows = (d?.summary_rows ?? []).filter((r) => !onlyDiff || r.differs);

  return (
    <div className="mx-auto max-w-[1600px] p-4 sm:p-6">
      <PageHeader title="Compare contracts"
        description="Put up to four different contracts side by side: their summaries, key terms and the wording of each clause, checked against the playbook. The first contract is the reference the others are measured against."
        actions={d && <><Button variant="secondary" onClick={() => downloadFile(`/cross-comparison/export?${qs}&format=xlsx`, "contract-comparison.xlsx")}><FileDown /> Excel</Button>
          <Button variant="secondary" onClick={() => downloadFile(`/cross-comparison/export?${qs}&format=pdf`, "contract-comparison.pdf")}><FileDown /> PDF</Button></>} />

      <Card className="mb-4 p-3">
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
          {slots.map((v, i) => (
            <div key={i}>
              <p className="mb-1 text-xs font-semibold text-slate-500">{i === 0 ? "Reference contract" : `Contract ${i + 1}`}</p>
              <div className="flex gap-1">
                <AgreementPicker value={v} onChange={(x) => setSlot(i, x)} ariaLabel={i === 0 ? "Reference contract" : `Contract ${i + 1}`}
                  filter={(a) => a.processing_status === "completed" && (a.id === v || !slots.includes(a.id))} />
                {slots.length > 2 && <Button size="icon" variant="ghost" aria-label="Remove contract" onClick={() => removeSlot(i)}><X /></Button>}
              </div>
            </div>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3 text-[0.8125rem]">
          {slots.length < 4 && <Button size="sm" variant="secondary" onClick={() => setSlots([...slots, ""])}><Plus /> Add a contract</Button>}
          <label className="flex items-center gap-2"><input type="checkbox" checked={onlyDiff} onChange={(e) => setOnlyDiff(e.target.checked)} /> Only show what differs</label>
          <div className="ml-auto flex rounded-md border bg-white p-0.5">
            <Button size="sm" variant={!wording ? "secondary" : "ghost"} onClick={() => setWording(false)}><Rows3 /> Key terms</Button>
            <Button size="sm" variant={wording ? "secondary" : "ghost"} onClick={() => setWording(true)}><Columns3 /> Full wording</Button>
          </div>
        </div>
      </Card>

      {!ready ? <Card><EmptyState icon={<Columns3 className="h-6 w-6" />} title="Choose at least two different contracts"
          description="For example, two supply agreements with different suppliers, or a new draft and a contract you signed last year." /></Card>
        : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
        : !d ? <Skeleton className="h-96" /> : <>
          <div className="mb-3 flex flex-wrap gap-2 text-[0.8125rem]">
            <Badge tone="amber">{d.stats.differ} of {d.stats.clause_types} clause types differ</Badge>
            {d.stats.missing_somewhere > 0 && <Badge tone="red">{d.stats.missing_somewhere} missing from at least one contract</Badge>}
          </div>
          <Card className="overflow-x-auto">
            <div className="min-w-fit">
              {/* contract headers */}
              <div className="sticky top-0 z-10 grid border-b bg-white" style={grid}>
                <div className="border-r p-3 text-xs font-semibold uppercase text-slate-500">Contract</div>
                {d.agreements.map((a, i) => (
                  <div key={a.id} className={cn("border-r p-3 last:border-r-0", i === 0 && "bg-primary-soft/40")}>
                    <div className="flex items-center gap-2"><span className="text-xs text-slate-500">{a.agreement_code} · v{a.version_number}</span>{i === 0 && <Badge tone="blue">Reference</Badge>}</div>
                    <Link to={`/agreements/${a.id}`} className="block truncate font-semibold text-slate-900 hover:text-primary" title={a.title}>{a.title}</Link>
                    <p className="truncate text-xs text-slate-500">{a.counterparty || "—"} · {a.agreement_type}</p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {a.risk_level && <Badge tone={RISK_TONE[a.risk_level]}>{a.risk_level} risk</Badge>}
                      {a.open_risks > 0 && <Badge>{a.open_risks} open risks</Badge>}
                      {(d.playbook_totals[i].red_line ?? 0) > 0 && <Badge tone="red">{d.playbook_totals[i].red_line} red line</Badge>}
                    </div>
                  </div>
                ))}
              </div>
              <Section title="Dates" />
              {[["Effective date", (a: Head) => fmtDate(a.effective_date)], ["Expiry date", (a: Head) => fmtDate(a.expiry_date)]].map(([label, f]) => {
                const vals = d.agreements.map(f as (a: Head) => string);
                if (onlyDiff && new Set(vals).size === 1) return null;
                return <GridRow key={label as string} grid={grid} label={label as string} differs={new Set(vals).size > 1}>{vals.map((v, i) => <div key={i} className="border-r p-3 text-[0.8125rem] last:border-r-0">{v}</div>)}</GridRow>;
              })}
              <Section title="Summary" note={summaryRows.length === 0 ? (onlyDiff ? "The summaries match." : "No summary yet.") : undefined} />
              {summaryRows.map((r) => (
                <GridRow key={r.key} grid={grid} label={r.label} differs={r.differs}>
                  {r.values.map((v, i) => <div key={i} className="whitespace-pre-wrap border-r p-3 text-[0.8125rem] text-slate-700 last:border-r-0">{v ? v.split("; ").map((x, j) => <p key={j}>{x}</p>) : <span className="italic text-slate-400">Not stated</span>}</div>)}
                </GridRow>
              ))}
              <Section title="Clauses" note={clauseRows.length === 0 ? "Every clause type matches the reference." : undefined} />
              {clauseRows.map((r) => (
                <GridRow key={r.category} grid={grid} label={r.label} differs={r.differs}>
                  {r.cells.map((c, i) => <ClauseCell key={i} c={c} ag={d.agreements[i]} reference={i === 0} wording={wording} />)}
                </GridRow>
              ))}
            </div>
          </Card>
          <p className="mt-2 text-xs text-slate-500">Key terms are read from each clause's wording. “Similar to reference” measures how close the wording is to the reference contract. In full wording, green text is wording the reference does not have (shown when the clauses are at least 60% similar). The Legal team decides what the differences mean.</p>
        </>}
    </div>
  );
}

function Section({ title, note }: { title: string; note?: string }) {
  return <div className="border-b bg-slate-50 px-3 py-2 text-xs font-bold uppercase tracking-wider text-slate-500">{title}{note && <span className="ml-3 font-normal normal-case tracking-normal">{note}</span>}</div>;
}

function GridRow({ grid, label, differs, children }: { grid: React.CSSProperties; label: string; differs: boolean; children: React.ReactNode }) {
  return (
    <div className="grid border-b" style={grid}>
      <div className="border-r p-3"><p className="text-[0.8125rem] font-semibold text-slate-800">{label}</p>{differs && <Badge tone="amber" className="mt-1">Differs</Badge>}</div>
      {children}
    </div>
  );
}

function ClauseCell({ c, ag, reference, wording }: { c: Cell; ag: Head; reference: boolean; wording: boolean }) {
  if (!c.clauses.length) return (
    <div className="border-r bg-rose-50/40 p-3 text-[0.8125rem] last:border-r-0">
      <p className="italic text-slate-500">Not in this contract</p>
      {c.playbook && <div className="mt-1"><PlaybookBadge p={c.playbook} /></div>}
    </div>);
  const sim = c.similarity;
  return (
    <div className={cn("border-r p-3 text-[0.8125rem] last:border-r-0", reference && "bg-primary-soft/20")}>
      <div className="flex flex-wrap items-center gap-1.5">
        {c.key_value && <span className="font-semibold text-slate-900">{c.key_value}</span>}
        <PlaybookBadge p={c.playbook} />
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
        {!reference && sim != null && <span>{sim >= 0.999 ? "Same wording as reference" : `${Math.round(sim * 100)}% similar to reference`}</span>}
        {!reference && sim == null && <span>Reference has no such clause</span>}
        {c.found_inside && <span>Found inside {c.clauses[0].clause_ref} {c.clauses[0].title}</span>}
        {c.open_risks.map((r) => <Badge key={r.id} tone={RISK_TONE[r.severity]}>{r.title}</Badge>)}
      </div>
      {wording && <div className="mt-2 max-h-80 overflow-y-auto rounded border bg-white p-2 leading-relaxed text-slate-700">
        <p className="mb-1 text-xs font-semibold text-slate-500">{c.clauses.map((x) => `${x.clause_ref} ${x.title}`).join(" · ")}</p>
        {!reference && c.diff_ops && (sim ?? 0) >= 0.6 ? <DiffText ops={c.diff_ops} side="target" /> : <span className="whitespace-pre-wrap">{c.clauses.map((x) => x.text).join("\n\n")}</span>}
      </div>}
      <Link to={openAt(ag.id, c.clauses)} className="mt-2 inline-flex items-center gap-1 text-xs text-primary hover:underline"><ExternalLink className="h-3 w-3" /> {c.clauses[0].clause_ref} in contract</Link>
    </div>
  );
}

// ---------------------------------------------------------------- one clause type across the repository
export function ClauseAcrossContracts() {
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const category = params.get("clause") ?? "";
  const agType = params.get("type") ?? "";
  const [value, setValue] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const set = (k: string, v: string) => { const n = new URLSearchParams(params); if (v) n.set(k, v); else n.delete(k); setParams(n, { replace: true }); setValue(""); setPicked([]); };

  const types = useQuery({ queryKey: ["clause-types", agType], queryFn: () => api.get<TypesOut>(`/clause-comparison/types${agType ? `?agreement_type=${encodeURIComponent(agType)}` : ""}`) });
  const q = useQuery({ queryKey: ["clause-across", category, agType], enabled: !!category,
    queryFn: () => api.get<Across>(`/clause-comparison?category=${category}${agType ? `&agreement_type=${encodeURIComponent(agType)}` : ""}`) });
  const rows = useMemo(() => (q.data?.rows ?? []).filter((r) => !value || (r.clauses.length ? (r.key_value ?? "Not stated") : "") === value), [q.data, value]);
  const pc = q.data?.playbook_counts;
  const toggle = (id: string) => setPicked((p) => p.includes(id) ? p.filter((x) => x !== id) : p.length < 4 ? [...p, id] : p);

  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="One clause across contracts"
        description="Pick a clause type, such as limitation of liability, to see how every contract you can open words it, its key term, and how it compares with the playbook."
        actions={picked.length >= 2 && <Button onClick={() => nav(`/review/compare-contracts?ids=${picked.join(",")}`)}><Columns3 /> Compare {picked.length} side by side</Button>} />
      <Card className="mb-4 p-3"><div className="grid gap-2 md:grid-cols-3">
        <Select value={category} onChange={(e) => set("clause", e.target.value)} aria-label="Clause type">
          <option value="">Choose a clause type…</option>
          {(types.data?.types ?? []).map((t) => <option key={t.category} value={t.category}>{t.label} ({t.contracts} contracts)</option>)}
        </Select>
        <Select value={agType} onChange={(e) => set("type", e.target.value)} aria-label="Contract type">
          <option value="">All contract types</option>
          {(types.data?.agreement_types ?? []).map((t) => <option key={t} value={t}>{t}</option>)}
        </Select>
        <p className="self-center text-xs text-slate-500">Tick up to four contracts to compare them side by side.</p>
      </div></Card>

      {!category ? <Card><EmptyState icon={<Rows3 className="h-6 w-6" />} title="Choose a clause type" description={types.data ? `${types.data.contracts} contracts are available to you.` : undefined} /></Card>
        : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
        : !q.data ? <Skeleton className="h-96" /> : <>
          <div className="mb-3 grid gap-3 md:grid-cols-2">
            <Card className="p-3"><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Against the playbook</p>
              <div className="flex flex-wrap gap-1.5">{(["red_line", "missing", "different", "fallback", "preferred"] as const).filter((k) => pc![k]).map((k) => <Badge key={k} tone={PB_TONE[k]}>{pc![k]} {PB_SHORT[k].toLowerCase()}</Badge>)}
                {pc!.no_playbook > 0 && <Badge>{pc!.no_playbook} with no playbook clause</Badge>}</div></Card>
            <Card className="p-3"><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Key term in each contract (click to filter)</p>
              <div className="flex flex-wrap gap-1.5">{q.data.key_values.map((k) => (
                <button key={k.value} onClick={() => setValue(value === k.value ? "" : k.value)}
                  className={cn("rounded-full border px-2.5 py-0.5 text-xs font-semibold", value === k.value ? "border-primary bg-primary text-white" : "border-slate-200 bg-slate-50 text-slate-700 hover:border-slate-400")}>{k.value} · {k.count}</button>))}
                {q.data.key_values.length === 0 && <span className="text-xs text-slate-500">—</span>}</div></Card>
          </div>
          {rows.length === 0 ? <Card><EmptyState title={`No contract has a ${q.data.label.toLowerCase()} clause`} /></Card> : (
            <div className="space-y-2">{rows.map((r) => (
              <Card key={r.agreement.id} className={cn("p-3", picked.includes(r.agreement.id) && "ring-2 ring-primary/40")}>
                <div className="flex flex-wrap items-start gap-3">
                  <input type="checkbox" className="mt-1" aria-label={`Select ${r.agreement.title}`} checked={picked.includes(r.agreement.id)}
                    disabled={!picked.includes(r.agreement.id) && picked.length >= 4} onChange={() => toggle(r.agreement.id)} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link to={`/agreements/${r.agreement.id}`} className="font-semibold text-slate-900 hover:text-primary">{r.agreement.title}</Link>
                      <span className="text-xs text-slate-500">{r.agreement.agreement_code} · {r.agreement.counterparty || "—"} · {r.agreement.agreement_type}</span>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[0.8125rem]">
                      {r.clauses.length ? <span className="font-semibold">{r.key_value ?? "Not stated"}</span> : <span className="italic text-slate-500">Not in this contract</span>}
                      <PlaybookBadge p={r.playbook} />
                      {r.found_inside && <span className="text-xs text-slate-500">Found inside {r.clauses[0].clause_ref} {r.clauses[0].title}</span>}
                    </div>
                    {r.clauses.length > 0 && <details className="mt-2 text-[0.8125rem]"><summary className="cursor-pointer text-xs text-primary">Show wording ({r.clauses.map((c) => c.clause_ref).join(", ")})</summary>
                      <p className="mt-1 whitespace-pre-wrap rounded border bg-slate-50 p-2 leading-relaxed text-slate-700">{r.clauses.map((c) => `${c.clause_ref} ${c.title}\n${c.text}`).join("\n\n")}</p></details>}
                  </div>
                  {r.clauses.length > 0 && <Link to={openAt(r.agreement.id, r.clauses)} className="inline-flex items-center gap-1 text-xs text-primary hover:underline"><ExternalLink className="h-3 w-3" /> Open in contract</Link>}
                </div>
              </Card>))}
            </div>)}
        </>}
    </div>
  );
}
