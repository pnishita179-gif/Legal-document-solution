import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Archive, CheckCircle2, ClipboardCopy, History, Pencil, Plus, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, Dialog, EmptyState, Field, Input, PageHeader, Select, Skeleton, Textarea } from "@/components/ui";
import { TypeOptions } from "@/components/common/pharma";
import { api } from "@/services/api";
import { useAction, useApprovers, useDebounce, useTaxonomy } from "@/hooks";
import { ClearFilters, FilterChip, SearchBox } from "@/components/common/FilterChip";
import { useAuth } from "@/services/auth";
import type { BankClause, Fallback } from "@/types";
import { CATEGORY_LABELS, catLabel, fmtDate } from "@/utils/format";

interface Form { title: string; category: string; clause_text: string; guidance: string; agreement_types: string[]; effective_date: string;
  fallbacks: Fallback[]; red_lines: { position: string; signals: string }[] }
const EMPTY: Form = { title: "", category: "quality_gmp", clause_text: "", guidance: "", agreement_types: [], effective_date: "", fallbacks: [], red_lines: [] };

/** The three tiers of one clause: preferred wording, fallbacks with their approver, and red lines. */
export function ClauseTiers({ preferred, fallbacks, redLines, guidance, open = false }: { preferred: string; fallbacks: Fallback[]; redLines: { position: string; signals: string[] }[]; guidance?: string; open?: boolean }) {
  return (
    <div className="space-y-2 text-[0.8125rem]">
      <div className="rounded-md border-l-4 border-emerald-500 bg-emerald-50/60 px-3 py-2">
        <p className="mb-0.5 text-[0.6875rem] font-semibold uppercase tracking-wide text-emerald-700">Preferred wording</p>
        <p className="leading-relaxed text-slate-700">{preferred}</p>
      </div>
      {fallbacks.length > 0 && <details open={open} className="rounded-md border-l-4 border-amber-400 bg-amber-50/60 px-3 py-2">
        <summary className="cursor-pointer text-[0.6875rem] font-semibold uppercase tracking-wide text-amber-800">Fallback wording ({fallbacks.length}) · needs approval</summary>
        <ol className="mt-1 space-y-2">{fallbacks.map((f, i) => <li key={i}>
          <p className="leading-relaxed text-slate-700">{f.text}</p>
          <p className="mt-0.5 text-xs text-amber-800">Approver: <b>{f.approver || "—"}</b>{f.note && <span className="text-slate-500"> · {f.note}</span>}</p></li>)}</ol>
      </details>}
      {redLines.length > 0 && <details open={open} className="rounded-md border-l-4 border-rose-500 bg-rose-50/60 px-3 py-2">
        <summary className="cursor-pointer text-[0.6875rem] font-semibold uppercase tracking-wide text-rose-700">Red lines ({redLines.length}) · never accept</summary>
        <ul className="mt-1 space-y-1.5">{redLines.map((r, i) => <li key={i}><p className="text-slate-700">{r.position}</p>
          <p className="text-xs text-slate-500">The system looks for: {r.signals.map((s) => `“${s}”`).join(", ")}</p></li>)}</ul>
      </details>}
      {guidance && <p className="rounded-md bg-slate-50 px-3 py-2 text-[0.78125rem] text-slate-600"><b className="text-slate-700">Why it matters: </b>{guidance}</p>}
    </div>
  );
}

export default function ClauseLibrary() {
  const { can } = useAuth();
  const [params] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const [cat, setCat] = useState("");
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const dq = useDebounce(q);
  const [edit, setEdit] = useState<BankClause | "new" | null>(null);
  const [f, setF] = useState<Form>(EMPTY);
  const [hist, setHist] = useState<string | null>(null);
  const { data: approvers } = useApprovers();
  const { data: tax } = useTaxonomy();
  const list = useQuery({ queryKey: ["clauses-lib", dq, cat, type, status], queryFn: () =>
    api.get<BankClause[]>(`/clause-library?q=${encodeURIComponent(dq)}&category=${cat}&status=${status}&agreement_type=${encodeURIComponent(type)}`) });
  const history = useQuery({ queryKey: ["clause-hist", hist], enabled: !!hist, queryFn: () => api.get<BankClause[]>(`/clause-library/${hist}/history`) });
  const approve = useAction((id: string) => api.post(`/clause-library/${id}/approve`), { success: "Clause approved and synced to the knowledge base", invalidate: [["clauses-lib"]] });
  const archive = useAction((id: string) => api.post(`/clause-library/${id}/archive`), { success: "Clause archived", invalidate: [["clauses-lib"]] });
  const openEdit = (c: BankClause | "new") => {
    setEdit(c);
    setF(c === "new" ? EMPTY : { title: c.title, category: c.category, clause_text: c.clause_text, guidance: c.guidance, agreement_types: c.agreement_types,
      effective_date: c.effective_date ?? "", fallbacks: c.fallbacks.map((x) => ({ ...x })), red_lines: c.red_lines.map((r) => ({ position: r.position, signals: r.signals.join(", ") })) });
  };
  const valid = f.title.trim().length >= 2 && f.clause_text.trim().length >= 5 && f.fallbacks.every((x) => x.text.trim().length >= 5) && f.red_lines.every((r) => r.position.trim().length >= 3);
  const save = useAction(() => {
    const body = { ...f, effective_date: f.effective_date || null, risk_category: f.category,
      red_lines: f.red_lines.map((r) => ({ position: r.position, signals: r.signals.split(",").map((s) => s.trim()).filter(Boolean) })) };
    return edit === "new" ? api.post("/clause-library", body) : api.put(`/clause-library/${(edit as BankClause).id}`, body);
  }, { success: edit === "new" ? "Clause created as draft" : "New draft version saved", invalidate: [["clauses-lib"]], onSuccess: () => setEdit(null) });
  const setFb = (i: number, k: keyof Fallback, v: string) => setF({ ...f, fallbacks: f.fallbacks.map((x, j) => j === i ? { ...x, [k]: v } : x) });
  const setRl = (i: number, k: "position" | "signals", v: string) => setF({ ...f, red_lines: f.red_lines.map((x, j) => j === i ? { ...x, [k]: v } : x) });

  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Clause bank" description="Each clause has the Company's preferred wording, fallback wording that is acceptable with a named approver, and red lines that are never accepted. The system checks every contract against it (open a contract → Risks → Clause bank check). Every edit is saved as a new draft and old versions are kept."
        actions={can("clauses.manage") && <Button onClick={() => openEdit("new")}><Plus /> New clause</Button>} />
      <Card className="mb-4 p-3"><div className="flex flex-wrap items-center gap-2">
        <SearchBox className="flex-1 sm:max-w-sm" placeholder="Search clauses and guidance" value={q} onChange={setQ} label="Search clauses" />
        <FilterChip label="Category" value={cat} onChange={setCat} options={Object.entries(CATEGORY_LABELS).map(([k, v]) => ({ value: k, label: v }))} />
        <FilterChip label="Document type" value={type} onChange={setType}
          options={[...(tax?.families ?? []).flatMap((fam) => fam.types.map((t) => ({ value: t, label: t, group: fam.name }))), { value: "Other", label: "Other", group: "Other" }]} />
        <FilterChip label="Status" value={status} onChange={setStatus}
          options={[{ value: "approved", label: "Approved", dot: "#22c55e" }, { value: "draft", label: "Draft", dot: "#f59e0b" }, { value: "archived", label: "Archived", dot: "#94a3b8" }]} />
        <ClearFilters show={!!(cat || type || status)} onClear={() => { setCat(""); setType(""); setStatus(""); }} />
      </div></Card>
      {list.isLoading ? <Skeleton className="h-64" /> : list.data?.length === 0 ? <Card><EmptyState title="No clauses found" /></Card> : (
        <div className="grid gap-3 lg:grid-cols-2">{list.data?.map((c) => (
          <Card key={c.id} className="flex flex-col"><div className="flex-1 space-y-2 p-4">
            <div className="flex flex-wrap items-center gap-2"><p className="text-sm font-semibold">{c.title}</p><Badge tone="blue">{catLabel(c.category)}</Badge>
              <Badge tone={c.approval_status === "approved" ? "green" : c.approval_status === "archived" ? "neutral" : "amber"}>{c.approval_status}</Badge><Badge>v{c.version}</Badge>
              {c.source === "starter" && <Badge tone="purple" title="Shipped with the system as a starting point. Have Legal review it and edit it to the Company's position.">Starter</Badge>}
              {c.is_demo && <Badge tone="amber">Demo</Badge>}</div>
            <ClauseTiers preferred={c.clause_text} fallbacks={c.fallbacks} redLines={c.red_lines} guidance={c.guidance} />
            <p className="text-xs text-slate-400">{c.agreement_types.length ? c.agreement_types.join(", ") : "All document types"} · Effective {fmtDate(c.effective_date)}</p>
          </div>
            <div className="flex flex-wrap gap-1 border-t px-3 py-2">
              <Button size="sm" variant="ghost" onClick={() => { navigator.clipboard.writeText(c.clause_text); toast.success("Preferred wording copied"); }}><ClipboardCopy /> Copy</Button>
              <Button size="sm" variant="ghost" onClick={() => setHist(c.id)}><History /> History</Button>
              {can("clauses.manage") && <Button size="sm" variant="ghost" onClick={() => openEdit(c)}><Pencil /> Edit</Button>}
              {can("clauses.approve") && c.approval_status === "draft" && <Button size="sm" variant="ghost" onClick={() => approve.mutate(c.id)}><CheckCircle2 /> Approve</Button>}
              {can("clauses.manage") && c.approval_status !== "archived" && <Button size="sm" variant="ghost" onClick={() => archive.mutate(c.id)}><Archive /> Archive</Button>}
            </div></Card>))}</div>)}

      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={edit === "new" ? "New clause" : "Edit clause (creates a new draft version)"} size="lg"
        footer={<><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button disabled={!valid} loading={save.isPending} onClick={() => save.mutate(undefined)}>Save draft</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Title" required><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
          <Field label="Category" required><Select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{Object.entries(CATEGORY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          <div className="sm:col-span-2"><Field label="Preferred wording" required hint="The Company's standard position"><Textarea rows={4} value={f.clause_text} onChange={(e) => setF({ ...f, clause_text: e.target.value })} /></Field></div>

          <div className="space-y-2 sm:col-span-2">
            <div className="flex items-center justify-between"><p className="text-sm font-medium">Fallback wording <span className="font-normal text-slate-500">— acceptable if the other side pushes back, with approval</span></p>
              <Button size="sm" variant="secondary" onClick={() => setF({ ...f, fallbacks: [...f.fallbacks, { text: "", approver: "Head of Legal", note: "" }] })}><Plus /> Add fallback</Button></div>
            {f.fallbacks.map((x, i) => <div key={i} className="space-y-2 rounded-md border border-amber-200 bg-amber-50/40 p-2">
              <div className="flex gap-2"><Textarea rows={2} className="flex-1" placeholder="Fallback wording" value={x.text} onChange={(e) => setFb(i, "text", e.target.value)} aria-label={`Fallback ${i + 1} wording`} />
                <Button variant="ghost" size="iconSm" aria-label="Remove fallback" onClick={() => setF({ ...f, fallbacks: f.fallbacks.filter((_, j) => j !== i) })}><Trash2 /></Button></div>
              <div className="grid gap-2 sm:grid-cols-2">
                <Input list="clause-approvers" placeholder="Who must approve" value={x.approver} onChange={(e) => setFb(i, "approver", e.target.value)} aria-label={`Fallback ${i + 1} approver`} />
                <Input placeholder="When to use it (optional)" value={x.note} onChange={(e) => setFb(i, "note", e.target.value)} aria-label={`Fallback ${i + 1} note`} /></div>
            </div>)}
            <datalist id="clause-approvers">{approvers?.map((a) => <option key={a} value={a} />)}</datalist>
          </div>

          <div className="space-y-2 sm:col-span-2">
            <div className="flex items-center justify-between"><p className="text-sm font-medium">Red lines <span className="font-normal text-slate-500">— positions never to accept</span></p>
              <Button size="sm" variant="secondary" onClick={() => setF({ ...f, red_lines: [...f.red_lines, { position: "", signals: "" }] })}><Plus /> Add red line</Button></div>
            {f.red_lines.map((x, i) => <div key={i} className="flex gap-2 rounded-md border border-rose-200 bg-rose-50/40 p-2">
              <div className="grid flex-1 gap-2">
                <Input placeholder="The position, e.g. Recall costs split regardless of fault" value={x.position} onChange={(e) => setRl(i, "position", e.target.value)} aria-label={`Red line ${i + 1}`} />
                <Input placeholder="Phrases that show it, comma separated, e.g. shared equally, irrespective of the cause" value={x.signals} onChange={(e) => setRl(i, "signals", e.target.value)} aria-label={`Red line ${i + 1} phrases`} /></div>
              <Button variant="ghost" size="iconSm" aria-label="Remove red line" onClick={() => setF({ ...f, red_lines: f.red_lines.filter((_, j) => j !== i) })}><Trash2 /></Button></div>)}
          </div>

          <div className="sm:col-span-2"><Field label="Guidance" hint="Why it matters and how to negotiate"><Textarea rows={2} value={f.guidance} onChange={(e) => setF({ ...f, guidance: e.target.value })} /></Field></div>
          <div className="sm:col-span-2"><Field label="Document types" hint="Leave empty to use it for every document type">
            <div className="flex flex-wrap gap-1.5">{f.agreement_types.map((t) => <span key={t} className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700">{t}
              <button type="button" aria-label={`Remove ${t}`} onClick={() => setF({ ...f, agreement_types: f.agreement_types.filter((x) => x !== t) })}><X className="h-3 w-3" /></button></span>)}</div>
            <Select className={f.agreement_types.length ? "mt-1.5" : ""} value="" onChange={(e) => e.target.value && !f.agreement_types.includes(e.target.value) && setF({ ...f, agreement_types: [...f.agreement_types, e.target.value] })} aria-label="Add document type">
              <option value="">Add a document type…</option><TypeOptions /></Select></Field></div>
          <Field label="Effective date"><Input type="date" value={f.effective_date} onChange={(e) => setF({ ...f, effective_date: e.target.value })} /></Field>
        </div>
      </Dialog>

      <Dialog open={!!hist} onOpenChange={(o) => !o && setHist(null)} title="Version history" size="lg">
        <ol className="space-y-3">{history.data?.map((h) => <li key={h.id} className="rounded-md border p-3"><p className="mb-2 text-sm font-medium">v{h.version} <Badge>{h.approval_status}</Badge> <span className="text-xs text-slate-400">{fmtDate(h.updated_at, true)}</span></p>
          <ClauseTiers preferred={h.clause_text} fallbacks={h.fallbacks} redLines={h.red_lines} guidance={h.guidance} /></li>)}</ol>
      </Dialog>
    </div>
  );
}
