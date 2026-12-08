import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, FileDown, GitCompare, Link2, Link2Off } from "lucide-react";
import { Badge, Button, Card, CardBody, EmptyState, ErrorState, PageHeader, Select, Skeleton } from "@/components/ui";
import { DiffText, ModeBadge } from "@/components/common/domain";
import { api, downloadFile } from "@/services/api";
import { AgreementPicker } from "@/components/common/AgreementPicker";
import type { AgreementDetail, Comparison as Cmp, ComparisonItem } from "@/types";
import { catLabel, cn } from "@/utils/format";

const TONE: Record<string, string> = { added: "border-l-green-500 bg-green-50/40", deleted: "border-l-red-500 bg-red-50/40", modified: "border-l-amber-500 bg-amber-50/30", moved: "border-l-blue-400", renumbered: "border-l-slate-300", unchanged: "border-l-transparent" };

function Row({ it, mode }: { it: ComparisonItem; mode: "text" | "semantic" }) {
  const sem = it.semantic_change;
  return (
    <div id={`chg-${it.order}`} className={cn("grid grid-cols-2 border-b border-l-4", TONE[it.change_type])}>
      <div className="border-r p-4">
        {it.base_text != null ? <>
          <p className="mb-1 text-xs font-semibold text-slate-500">{it.base_clause_ref} {it.base_title}</p>
          <p className="text-[0.84375rem] leading-relaxed text-slate-700">{mode === "text" && it.change_type === "modified" ? <DiffText ops={it.diff_ops} side="base" /> : <span className={cn("whitespace-pre-wrap", it.change_type === "deleted" && "del")}>{it.base_text}</span>}</p>
        </> : <p className="text-xs italic text-slate-400">Not present in original</p>}
      </div>
      <div className="p-4">
        <div className="mb-1 flex flex-wrap items-center gap-2"><p className="text-xs font-semibold text-slate-500">{it.target_clause_ref} {it.target_title}</p>
          {it.change_type !== "unchanged" && <Badge tone={it.change_type === "added" ? "green" : it.change_type === "deleted" ? "red" : it.change_type === "modified" ? "amber" : "blue"}>{it.change_type}</Badge>}
          {it.category && it.change_type !== "unchanged" && <Badge>{catLabel(it.category)}</Badge>}
          {it.similarity != null && it.change_type === "modified" && <span className="text-[0.6875rem] text-slate-400">{Math.round(it.similarity * 100)}% similar</span>}</div>
        {it.target_text != null ? <p className="text-[0.84375rem] leading-relaxed text-slate-700">{mode === "text" && it.change_type === "modified" ? <DiffText ops={it.diff_ops} side="target" /> : <span className={cn("whitespace-pre-wrap", it.change_type === "added" && "ins")}>{it.target_text}</span>}</p>
          : <p className="text-xs italic text-slate-400">Removed in revision</p>}
        {mode === "semantic" && sem && (sem.ai_explanation || sem.explanation) && (
          <div className="mt-3 rounded-md border border-amber-200 bg-white p-3 text-[0.8125rem]"><div className="mb-1 flex items-center gap-2"><span className="text-xs font-semibold text-amber-800">Contractual impact</span><ModeBadge mode={sem.mode} />{sem.kinds?.map((k) => <Badge key={k}>{k}</Badge>)}</div>
            <p className="text-slate-700">{sem.ai_explanation ?? sem.explanation}</p></div>)}
      </div>
    </div>
  );
}

export default function Comparison() {
  const [params, setParams] = useSearchParams();
  const agreementId = params.get("agreement") ?? "";
  const ag = useQuery({ queryKey: ["agreement", agreementId], enabled: !!agreementId, queryFn: () => api.get<AgreementDetail>(`/agreements/${agreementId}`) });
  const versions = (ag.data?.versions ?? []).filter((v) => v.processing_status === "completed");
  const base = params.get("base") ?? versions[versions.length - 2]?.id ?? "";
  const target = params.get("target") ?? versions[versions.length - 1]?.id ?? "";
  const [mode, setMode] = useState<"text" | "semantic">("semantic");
  const [hideUnchanged, setHideUnchanged] = useState(true);
  const [sync, setSync] = useState(true);
  const [idx, setIdx] = useState(0);
  const cmp = useQuery({ queryKey: ["comparison", base, target], enabled: !!base && !!target && base !== target, queryFn: () => api.post<Cmp>("/comparisons", { base_version_id: base, target_version_id: target }) });
  const set = (k: string, v: string) => { const n = new URLSearchParams(params); n.set(k, v); if (k === "agreement") { n.delete("base"); n.delete("target"); } setParams(n); };
  const items = (cmp.data?.items ?? []).filter((i) => !hideUnchanged || i.change_type !== "unchanged");
  const changes = items.filter((i) => i.change_type !== "unchanged" && i.change_type !== "renumbered");
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => { setIdx(0); }, [base, target]);
  const jump = (d: number) => {
    const n = Math.max(0, Math.min(changes.length - 1, idx + d));
    setIdx(n);
    document.getElementById(`chg-${changes[n]?.order}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };
  const s = cmp.data?.stats;
  const rc = cmp.data?.risk_changes;
  return (
    <div className="mx-auto max-w-[1600px] p-4 sm:p-6">
      <PageHeader title="Compare versions" description="Choose two versions of a contract to see what was added, removed or changed, and what each change means (for example, “payment period changes from 30 to 60 days”)."
        actions={cmp.data && <><Button variant="secondary" onClick={() => downloadFile(`/comparisons/${cmp.data!.id}/report?format=pdf`, "comparison.pdf")}><FileDown /> PDF report</Button>
          <Button variant="secondary" onClick={() => downloadFile(`/comparisons/${cmp.data!.id}/report?format=xlsx`, "comparison.xlsx")}><FileDown /> Excel</Button></>} />
      <Card className="mb-4 p-3"><div className="grid gap-2 md:grid-cols-4">
        <AgreementPicker value={agreementId} onChange={(id) => set("agreement", id)} filter={(a) => (a.current_version ?? 0) > 1}
          detail={(a) => `${a.agreement_code} · ${a.current_version} versions`} />
        <Select value={base} onChange={(e) => set("base", e.target.value)} aria-label="Original version" disabled={!versions.length}>{versions.map((v) => <option key={v.id} value={v.id}>Original: v{v.version_number} — {v.label}</option>)}</Select>
        <Select value={target} onChange={(e) => set("target", e.target.value)} aria-label="Revised version" disabled={!versions.length}>{versions.map((v) => <option key={v.id} value={v.id}>Revised: v{v.version_number} — {v.label}</option>)}</Select>
        <div className="flex rounded-md border bg-white p-0.5"><Button className="flex-1" size="sm" variant={mode === "text" ? "secondary" : "ghost"} onClick={() => setMode("text")}>Text diff</Button>
          <Button className="flex-1" size="sm" variant={mode === "semantic" ? "secondary" : "ghost"} onClick={() => setMode("semantic")}>Semantic</Button></div>
      </div></Card>
      {!agreementId ? <Card><EmptyState icon={<GitCompare className="h-6 w-6" />} title="Select an agreement with two or more versions" /></Card>
        : base === target ? <Card><EmptyState title="Choose two different versions" /></Card>
        : cmp.isError ? <ErrorState error={cmp.error} onRetry={() => cmp.refetch()} />
        : cmp.isLoading || !cmp.data ? <Skeleton className="h-96" /> : <>
          <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">
            {[["Total changes", s!.total_changes], ["Added", s!.added], ["Deleted", s!.deleted], ["Modified", s!.modified], ["Moved", s!.moved], ["Financial", s!.financial_changes], ["Liability", s!.liability_changes], ["Termination", s!.termination_changes]].map(([k, v]) => (
              <Card key={k as string} className="px-3 py-2"><p className="text-[0.6875rem] text-slate-500">{k}</p><p className="text-xl font-semibold">{v}</p></Card>))}
          </div>
          {rc && (rc.new_risks.length + rc.resolved_risks.length + rc.changed_risks.length > 0) && (
            <Card className="mb-4"><CardBody className="grid gap-3 py-3 text-[0.8125rem] md:grid-cols-3">
              <div><p className="mb-1 text-xs font-semibold uppercase text-red-700">Newly introduced risks</p>{rc.new_risks.map((r) => <p key={r.title}>• {r.title} <Badge tone="red">{r.severity}</Badge></p>)}{rc.new_risks.length === 0 && "—"}</div>
              <div><p className="mb-1 text-xs font-semibold uppercase text-green-700">Resolved risks</p>{rc.resolved_risks.map((r) => <p key={r.title}>• {r.title}</p>)}{rc.resolved_risks.length === 0 && "—"}</div>
              <div><p className="mb-1 text-xs font-semibold uppercase text-amber-700">Changed risks</p>{rc.changed_risks.map((r) => <p key={r.title}>• {r.title} ({r.from} → {r.to})</p>)}{rc.changed_risks.length === 0 && "—"}
                <p className="mt-1 text-xs text-slate-500">Risk score {Math.round(rc.base_score ?? 0)} → {Math.round(rc.target_score ?? 0)}</p></div>
            </CardBody></Card>)}
          <Card>
            <div className="sticky top-0 z-10 flex flex-wrap items-center gap-2 border-b bg-white px-4 py-2">
              <span className="text-sm font-medium">v{cmp.data.base_version} → v{cmp.data.target_version}</span><ModeBadge mode={cmp.data.mode} />
              <label className="ml-4 flex items-center gap-2 text-[0.8125rem]"><input type="checkbox" checked={hideUnchanged} onChange={(e) => setHideUnchanged(e.target.checked)} /> Hide unchanged</label>
              <Button size="sm" variant="ghost" onClick={() => setSync((x) => !x)}>{sync ? <Link2 /> : <Link2Off />}{sync ? "Synchronized" : "Independent"} scrolling</Button>
              <div className="ml-auto flex items-center gap-1"><span className="text-xs text-slate-500">Change {changes.length ? idx + 1 : 0} / {changes.length}</span>
                <Button size="iconSm" variant="secondary" aria-label="Previous change" onClick={() => jump(-1)}><ArrowUp /></Button><Button size="iconSm" variant="secondary" aria-label="Next change" onClick={() => jump(1)}><ArrowDown /></Button></div>
            </div>
            <div className="grid grid-cols-2 border-b bg-slate-50 text-xs font-semibold uppercase text-slate-500"><div className="border-r px-4 py-2">Original</div><div className="px-4 py-2">Revised</div></div>
            {sync ? <div ref={scroller}>{items.map((it) => <Row key={it.id} it={it} mode={mode} />)}</div> : (
              <div className="grid grid-cols-2">
                <div className="max-h-[70vh] overflow-y-auto border-r">{items.map((it) => <div key={it.id} className={cn("border-b border-l-4 p-4 text-[0.84375rem]", TONE[it.change_type])}>{it.base_text ? <><p className="mb-1 text-xs font-semibold text-slate-500">{it.base_clause_ref} {it.base_title}</p>{mode === "text" && it.change_type === "modified" ? <DiffText ops={it.diff_ops} side="base" /> : it.base_text}</> : <i className="text-xs text-slate-400">—</i>}</div>)}</div>
                <div className="max-h-[70vh] overflow-y-auto">{items.map((it) => <div key={it.id} className={cn("border-b border-l-4 p-4 text-[0.84375rem]", TONE[it.change_type])}>{it.target_text ? <><p className="mb-1 text-xs font-semibold text-slate-500">{it.target_clause_ref} {it.target_title}</p>{mode === "text" && it.change_type === "modified" ? <DiffText ops={it.diff_ops} side="target" /> : it.target_text}</> : <i className="text-xs text-slate-400">—</i>}</div>)}</div>
              </div>)}
            {items.length === 0 && <EmptyState title="No differences" />}
          </Card>
          <p className="mt-2 text-xs text-slate-500">Green = added · Red = deleted · Amber = modified · Blue = moved. Differences are inferred between stored versions; they are distinct from tracked changes retained inside a file.</p>
        </>}
    </div>
  );
}
