import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, LocateFixed, Loader2 } from "lucide-react";
import { Badge, Button, Card, EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { ClauseTiers } from "@/pages/knowledge/ClauseLibrary";
import { api } from "@/services/api";
import type { BankCheck, BankCheckItem, BankStatus } from "@/types";

const STATUS: Record<BankStatus, { label: string; tone: "red" | "amber" | "neutral" | "green" | "blue"; help: string }> = {
  red_line: { label: "Red line", tone: "red", help: "Must be changed before signing" },
  missing: { label: "Missing", tone: "amber", help: "The bank expects this clause for this document type" },
  different: { label: "Different wording", tone: "blue", help: "Read it and compare with our wording" },
  fallback: { label: "Fallback", tone: "amber", help: "Acceptable with approval" },
  preferred: { label: "Preferred", tone: "green", help: "Matches our standard wording" },
};
const ORDER: BankStatus[] = ["red_line", "missing", "different", "fallback", "preferred"];

function Item({ it, onLocate }: { it: BankCheckItem; onLocate: (ids: string[]) => void }) {
  const [open, setOpen] = useState(it.status === "red_line" || it.status === "missing");
  const s = STATUS[it.status];
  const cc = it.contract_clause;
  return (
    <Card className={it.status === "red_line" ? "border-rose-300" : ""}>
      <button className="flex w-full flex-wrap items-center gap-2 p-3 text-left" onClick={() => setOpen(!open)} aria-expanded={open}>
        <Badge tone={s.tone}>{s.label}</Badge>
        <span className="text-sm font-semibold text-slate-900">{it.bank_clause.title}</span>
        <span className="text-xs text-slate-500">{it.bank_clause.category_label}{cc ? ` · clause ${cc.clause_ref}` : ""}</span>
        <span className="ml-auto text-xs text-slate-500">
          {it.status === "red_line" && it.red_line ? <span className="font-medium text-rose-700">{it.red_line.position}</span>
            : it.status === "fallback" && it.fallback ? <>Needs approval: <b className="text-amber-800">{it.fallback.approver}</b></>
              : it.status === "different" ? `${Math.round(it.similarity * 100)}% like our wording` : s.help}</span>
      </button>
      {open && <div className="grid gap-3 border-t p-3 lg:grid-cols-2">
        <div className="space-y-2">
          <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-slate-500">In this contract</p>
          {cc ? <>
            <div className="rounded-md border bg-white px-3 py-2 text-[0.8125rem] leading-relaxed text-slate-700">
              <p className="mb-1 text-xs font-medium text-slate-500">Clause {cc.clause_ref} — {cc.title}</p>{cc.text}</div>
            {it.found_inside && <p className="text-xs text-amber-700">There is no separate clause for this. The system found it mentioned inside clause {cc.clause_ref}. Check it covers the Company's position.</p>}
            {it.red_line && <p className="text-xs text-rose-700">Red line found: the contract says “{it.red_line.signal}”.</p>}
            {it.extra_wording && <p className="text-xs text-slate-500">The contract adds wording of its own around ours. Read the whole clause.</p>}
            {cc.paragraph_ids.length > 0 && <Button size="sm" variant="ghost" onClick={() => onLocate(cc.paragraph_ids)}><LocateFixed /> Show in document</Button>}
          </> : <p className="rounded-md border border-dashed px-3 py-4 text-[0.8125rem] text-slate-500">Not found. Add the preferred wording, or record why this contract does not need it.</p>}
        </div>
        <div className="space-y-2">
          <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-slate-500">Clause bank{it.bank_clause.source === "starter" && <Badge tone="purple" className="ml-2">Starter</Badge>}</p>
          <ClauseTiers preferred={it.bank_clause.preferred} fallbacks={it.bank_clause.fallbacks} redLines={it.bank_clause.red_lines} guidance={it.bank_clause.guidance} />
        </div>
      </div>}
    </Card>
  );
}

export function ClauseBankCheckTab({ agreementId, versionId, onLocate }: { agreementId: string; versionId: string; onLocate: (ids: string[]) => void }) {
  const nav = useNavigate();
  const [filter, setFilter] = useState<BankStatus | "">("");
  const q = useQuery({ queryKey: ["clause-bank-check", agreementId, versionId], queryFn: () => api.get<BankCheck>(`/agreements/${agreementId}/clause-bank-check?version_id=${versionId}`),
    refetchInterval: (query) => query.state.data?.state === "processing" ? 4000 : false });
  if (q.isLoading) return <Skeleton className="m-4 h-40" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  if (d.state === "processing") return <EmptyState icon={<Loader2 className="animate-spin" />} title="Still reading this version" description="The check runs as soon as processing finishes." />;
  if (d.state !== "done") return <EmptyState icon={<BookOpen />} title="No clause bank clauses apply to this document type"
    description="Add clauses for this type in Library → Clause bank, or leave a clause's document types empty to use it everywhere." action={<Button variant="secondary" onClick={() => nav("/library/clauses")}>Open the clause bank</Button>} />;
  const items = d.items.filter((i) => !filter || i.status === filter);
  return (
    <div className="space-y-3 p-4">
      <div>
        <p className="text-sm text-slate-600">Each clause in version {d.version_number} compared with the clause bank for <b>{d.agreement_type}</b>. Worst results come first.</p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          <button onClick={() => setFilter("")} className={`rounded-full border px-2.5 py-0.5 text-xs ${!filter ? "border-primary bg-primary-soft text-primary" : "text-slate-600"}`}>All {d.items.length}</button>
          {ORDER.map((k) => d.summary[k] > 0 && <button key={k} onClick={() => setFilter(filter === k ? "" : k)}
            className={`rounded-full border px-2.5 py-0.5 text-xs ${filter === k ? "border-primary bg-primary-soft text-primary" : "text-slate-600"}`}>{STATUS[k].label} {d.summary[k]}</button>)}
        </div>
        {!!d.approvals_needed?.length && <p className="mt-2 rounded-md bg-amber-50 px-3 py-2 text-[0.8125rem] text-amber-900">Fallback wording is used, so this contract needs sign-off from: <b>{d.approvals_needed.join(", ")}</b>.</p>}
        {d.summary.red_line > 0 && <p className="mt-2 rounded-md bg-rose-50 px-3 py-2 text-[0.8125rem] text-rose-800">{d.summary.red_line} red line{d.summary.red_line > 1 ? "s" : ""} found. These positions must be changed before the contract is signed.</p>}
      </div>
      {items.map((it) => <Item key={it.bank_clause.id} it={it} onLocate={onLocate} />)}
    </div>
  );
}
