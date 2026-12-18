import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ClipboardList, ExternalLink, Pencil, Plus, Send, Upload } from "lucide-react";
import { Badge, Button, Card, Checkbox, Dialog, EmptyState, Field, Input, PageHeader, Select, Skeleton, Textarea } from "@/components/ui";
import { TypeOptions } from "@/components/common/pharma";
import { Segmented } from "@/components/common/FilterChip";
import { useAction, useDebounce, useDepartments } from "@/hooks";
import { api, ApiError } from "@/services/api";
import { useAuth } from "@/services/auth";
import type { ContractRequest, RequestCheck, RequestStatus } from "@/types";
import { fmtDate } from "@/utils/format";

const TONE: Record<RequestStatus, "neutral" | "blue" | "amber" | "green" | "red" | "purple"> = {
  draft: "neutral", submitted: "blue", more_info_needed: "amber", accepted: "green", declined: "red", contract_uploaded: "purple",
};
const OPEN: RequestStatus[] = ["draft", "submitted", "more_info_needed", "accepted"];

type FormState = {
  title: string; contract_type: string; counterparty: string; our_entity: string; contract_value: string; currency: string;
  value_not_applicable: boolean; purpose: string; jurisdiction: string; required_by: string; notes: string; department_id: string;
};
const EMPTY: FormState = { title: "", contract_type: "Other", counterparty: "", our_entity: "", contract_value: "", currency: "INR", value_not_applicable: false,
  purpose: "", jurisdiction: "", required_by: "", notes: "", department_id: "" };
const toBody = (f: FormState) => ({ ...f, contract_value: f.contract_value === "" ? null : Number(f.contract_value), required_by: f.required_by || null,
  department_id: f.department_id || null });
const money = (r: Pick<ContractRequest, "contract_value" | "currency" | "value_not_applicable">) =>
  r.value_not_applicable ? "No contract value" : r.contract_value != null ? `${r.currency} ${r.contract_value.toLocaleString("en-IN")}` : "—";

export default function Requests() {
  const { can, user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [view, setView] = useState<"open" | "done" | "all">("open");
  const list = useQuery({ queryKey: ["contract-requests"], queryFn: () => api.get<ContractRequest[]>("/contract-requests") });
  const [editing, setEditing] = useState<ContractRequest | "new" | null>(null);
  const openId = params.get("open");
  const setOpen = (id: string | null) => { const n = new URLSearchParams(params); if (id) n.set("open", id); else n.delete("open"); setParams(n, { replace: true }); };
  const isLegal = can("workflow.assign");
  const rows = (list.data ?? []).filter((r) => view === "all" || (view === "open" ? OPEN.includes(r.status) : !OPEN.includes(r.status)));
  const withLegal = (list.data ?? []).filter((r) => r.status === "submitted").length;
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Contract requests"
        description="Ask Legal for a new contract. Give the type, the parties, the value, the purpose, the jurisdiction and the date you need it by; the system lists anything missing before the request reaches Legal."
        actions={can("agreements.create") && <Button onClick={() => setEditing("new")}><Plus /> New request</Button>} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Segmented label="Show" value={view} onChange={setView} options={[["open", "Open"], ["done", "Done"], ["all", "All"]]} />
        {isLegal && withLegal > 0 && <Badge tone="blue">{withLegal} waiting for Legal</Badge>}
      </div>
      <Card>
        {list.isLoading ? <div className="p-4"><Skeleton className="h-24" /></div> : rows.length === 0 ? (
          <EmptyState icon={<ClipboardList className="h-6 w-6" />} title={view === "open" ? "No open requests" : "No requests"}
            description={can("agreements.create") ? "Use “New request” to ask Legal for a contract." : undefined} />
        ) : (
          <ul className="divide-y">{rows.map((r) => (
            <li key={r.id}><button onClick={() => setOpen(r.id)} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left hover:bg-slate-50">
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium">{r.title || "Untitled request"}</span>
                <span className="text-xs text-slate-500">{r.request_code} · {r.contract_type || "Type not set"}{r.counterparty && ` with ${r.counterparty}`} · {r.requester?.full_name}{r.department && ` (${r.department})`}</span>
              </span>
              {r.required_by && <span className="text-xs text-slate-500">Needed by <b>{fmtDate(r.required_by)}</b></span>}
              {r.status === "draft" && !r.check.ready && <Badge tone="amber">{r.check.missing.length} missing</Badge>}
              <Badge tone={TONE[r.status]}>{r.status_label}</Badge>
            </button></li>))}</ul>
        )}
      </Card>
      {openId && <RequestDetail id={openId} onClose={() => setOpen(null)} onEdit={(r) => { setOpen(null); setEditing(r); }} />}
      {editing && <RequestForm initial={editing === "new" ? null : editing} defaultDept={user?.department_id ?? ""} onClose={() => setEditing(null)}
        onSaved={(r) => { setEditing(null); setOpen(r.id); }} />}
    </div>
  );
}

function CheckPanel({ check }: { check?: RequestCheck }) {
  if (!check) return null;
  return (
    <div className="space-y-2">
      {check.ready ? <p className="flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800"><CheckCircle2 className="h-4 w-4" /> Everything Legal needs is filled in.</p> : (
        <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2">
          <p className="text-sm font-medium text-amber-900">Missing information ({check.missing.length})</p>
          <ul className="mt-1 space-y-0.5 text-[0.8125rem] text-amber-900">{check.missing.map((m) => <li key={m.field + m.message}>• <b>{m.label}:</b> {m.message}</li>)}</ul>
        </div>)}
      {check.warnings.length > 0 && <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
        <ul className="space-y-0.5 text-[0.8125rem] text-slate-700">{check.warnings.map((w, i) => <li key={i} className="flex gap-1.5"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />{w.message}</li>)}</ul></div>}
    </div>
  );
}

function RequestForm({ initial, defaultDept, onClose, onSaved }: { initial: ContractRequest | null; defaultDept: string; onClose: () => void; onSaved: (r: ContractRequest) => void }) {
  const { data: depts } = useDepartments();
  const [f, setF] = useState<FormState>(() => initial ? {
    title: initial.title, contract_type: initial.contract_type || "Other", counterparty: initial.counterparty, our_entity: initial.our_entity,
    contract_value: initial.contract_value?.toString() ?? "", currency: initial.currency, value_not_applicable: initial.value_not_applicable,
    purpose: initial.purpose, jurisdiction: initial.jurisdiction, required_by: initial.required_by ?? "", notes: initial.notes, department_id: initial.department_id ?? "",
  } : { ...EMPTY, department_id: defaultDept });
  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => setF((x) => ({ ...x, [k]: v }));
  const body = useDebounce(useMemo(() => toBody(f), [f]), 400);
  const check = useQuery({ queryKey: ["request-check", body, initial?.id], placeholderData: keepPreviousData,
    queryFn: () => api.post<RequestCheck>(`/contract-requests/check${initial ? `?request_id=${initial.id}` : ""}`, body) });
  const save = useAction(async (submit: boolean) => {
    const payload = { ...toBody(f), submit };
    return initial ? api.patch<ContractRequest>(`/contract-requests/${initial.id}`, payload) : api.post<ContractRequest>("/contract-requests", payload);
  }, { success: (r) => (r.status === "submitted" ? `${r.request_code} sent to Legal` : "Draft saved"), invalidate: [["contract-requests"]], onSuccess: onSaved,
    silentError: true });
  const legalAsked = initial?.status === "more_info_needed" ? initial.legal_note : "";
  const err = save.error instanceof ApiError ? save.error.message : save.error ? (save.error as Error).message : null;
  return (
    <Dialog open onOpenChange={(o) => { if (!o) onClose(); }} size="xl" title={initial ? `Edit ${initial.request_code}` : "New contract request"}
      description="Legal checks this before drafting or reviewing the contract. Anything missing is listed on the right."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button variant="secondary" loading={save.isPending && save.variables === false} onClick={() => save.mutate(false)}>Save draft</Button>
        <Button loading={save.isPending && save.variables === true} disabled={!check.data?.ready} onClick={() => save.mutate(true)}><Send /> Send to Legal</Button></>}>
      <div className="grid gap-5 lg:grid-cols-5">
        <div className="grid gap-3 sm:grid-cols-2 lg:col-span-3">
          <div className="sm:col-span-2"><Field label="Short title" required><Input value={f.title} onChange={(e) => set("title", e.target.value)} placeholder="e.g. Cold-chain logistics for the West region" /></Field></div>
          <Field label="Contract type" required><Select value={f.contract_type} onChange={(e) => set("contract_type", e.target.value)}><TypeOptions autoLabel="Choose…" /></Select></Field>
          <Field label="Department"><Select value={f.department_id} onChange={(e) => set("department_id", e.target.value)}><option value="">—</option>{depts?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
          <Field label="Other party" required><Input value={f.counterparty} onChange={(e) => set("counterparty", e.target.value)} placeholder="Company name" /></Field>
          <Field label="Our contracting company" hint="Leave blank for the usual entity"><Input value={f.our_entity} onChange={(e) => set("our_entity", e.target.value)} /></Field>
          <Field label="Estimated value" required={!f.value_not_applicable}>
            <div className="flex gap-2"><Select className="w-24" value={f.currency} onChange={(e) => set("currency", e.target.value)} disabled={f.value_not_applicable}>{["INR", "USD", "EUR", "GBP"].map((c) => <option key={c}>{c}</option>)}</Select>
              <Input type="number" min={0} value={f.contract_value} disabled={f.value_not_applicable} onChange={(e) => set("contract_value", e.target.value)} /></div>
          </Field>
          <div className="flex items-end pb-2"><Checkbox label="No contract value (e.g. an NDA)" checked={f.value_not_applicable} onChange={(e) => set("value_not_applicable", e.target.checked)} /></div>
          <Field label="Jurisdiction / governing law" required><Input value={f.jurisdiction} onChange={(e) => set("jurisdiction", e.target.value)} placeholder="e.g. India, courts of Mumbai" /></Field>
          <Field label="Needed by" required><Input type="date" value={f.required_by} onChange={(e) => set("required_by", e.target.value)} /></Field>
          <div className="sm:col-span-2"><Field label="Purpose" required hint="What is bought, sold or shared, and why"><Textarea rows={3} value={f.purpose} onChange={(e) => set("purpose", e.target.value)} /></Field></div>
          <div className="sm:col-span-2"><Field label={legalAsked ? "Your answer to Legal" : "Anything else Legal should know"} hint={legalAsked ? `Legal asked: ${legalAsked}` : undefined}><Textarea rows={legalAsked ? 4 : 2} value={f.notes} onChange={(e) => set("notes", e.target.value)} /></Field></div>
        </div>
        <div className="lg:col-span-2">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Before it goes to Legal</p>
          {legalAsked && <p className="mb-2 rounded-md border border-amber-200 bg-white px-3 py-2 text-[0.8125rem]"><b>Legal asked:</b> {legalAsked}<span className="mt-1 block text-slate-500">Write your reply in “Your answer to Legal”, then send it back.</span></p>}
          {check.data ? <CheckPanel check={check.data} /> : <Skeleton className="h-24" />}
          {err && <p className="mt-2 rounded-md bg-rose-50 px-3 py-2 text-[0.8125rem] text-rose-700">{err}</p>}
        </div>
      </div>
    </Dialog>
  );
}

function RequestDetail({ id, onClose, onEdit }: { id: string; onClose: () => void; onEdit: (r: ContractRequest) => void }) {
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["contract-request", id], queryFn: () => api.get<ContractRequest>(`/contract-requests/${id}`) });
  const [action, setAction] = useState<"accept" | "more_info" | "decline" | null>(null);
  const [note, setNote] = useState("");
  useEffect(() => { setNote(""); }, [action]);
  const decide = useAction(() => api.post<ContractRequest>(`/contract-requests/${id}/decision`, { action, note }), {
    success: (r) => `${r.request_code}: ${r.status_label}`, invalidate: [["contract-requests"], ["contract-request", id]], onSuccess: () => setAction(null) });
  const r = q.data;
  const rows: [string, string][] = r ? [["Contract type", r.contract_type || "—"], ["Other party", r.counterparty || "—"], ["Our company", r.our_entity || "Usual entity"],
    ["Value", money(r)], ["Jurisdiction", r.jurisdiction || "—"], ["Needed by", fmtDate(r.required_by)], ["Raised by", `${r.requester?.full_name ?? "—"}${r.department ? ` (${r.department})` : ""}`],
    ["Sent to Legal", fmtDate(r.submitted_at, true)]] : [];
  return (
    <Dialog open onOpenChange={(o) => { if (!o) onClose(); }} size="lg" title={r ? `${r.request_code} · ${r.title || "Untitled request"}` : "Contract request"}
      footer={r && <>
        {r.agreement && <Button variant="secondary" onClick={() => nav(`/agreements/${r.agreement!.id}`)}><ExternalLink /> Open {r.agreement.agreement_code}</Button>}
        {r.can_edit && <Button variant="secondary" onClick={() => onEdit(r)}><Pencil /> {r.status === "more_info_needed" ? "Answer and resend" : "Edit"}</Button>}
        {r.can_decide && <><Button variant="secondary" onClick={() => setAction("more_info")}>Ask for more information</Button>
          <Button variant="danger" onClick={() => setAction("decline")}>Decline</Button><Button onClick={() => setAction("accept")}>Accept</Button></>}
        {r.can_upload && <Button onClick={() => nav(`/upload?request=${r.id}`)}><Upload /> Upload the contract</Button>}
      </>}>
      {!r ? <Skeleton className="h-40" /> : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2"><Badge tone={TONE[r.status]}>{r.status_label}</Badge>
            {r.status === "accepted" && <span className="text-[0.8125rem] text-slate-600">Next: upload the draft or the other party's paper to start the review.</span>}</div>
          <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">{rows.map(([k, v]) => <div key={k}><dt className="text-[0.6875rem] font-medium uppercase text-slate-400">{k}</dt><dd>{v}</dd></div>)}</dl>
          <div><p className="text-[0.6875rem] font-medium uppercase text-slate-400">Purpose</p><p className="text-sm">{r.purpose || "—"}</p></div>
          {r.notes && <div><p className="text-[0.6875rem] font-medium uppercase text-slate-400">Notes</p><p className="text-sm">{r.notes}</p></div>}
          {r.legal_note && <p className="rounded-md border bg-slate-50 px-3 py-2 text-[0.8125rem]"><b>{r.handled_by ?? "Legal"}:</b> {r.legal_note}</p>}
          {OPEN.includes(r.status) && <CheckPanel check={r.check} />}
        </div>)}
      <Dialog open={!!action} onOpenChange={(o) => { if (!o) setAction(null); }} title={action === "accept" ? "Accept the request" : action === "decline" ? "Decline the request" : "Ask for more information"}
        description={action === "accept" ? "The requester is told to upload the contract; the upload is linked to this request." : "The requester sees your note."}
        footer={<><Button variant="secondary" onClick={() => setAction(null)}>Cancel</Button>
          <Button variant={action === "decline" ? "danger" : "primary"} loading={decide.isPending} disabled={action !== "accept" && !note.trim()} onClick={() => decide.mutate(undefined)}>Confirm</Button></>}>
        <Field label={action === "accept" ? "Note (optional)" : action === "decline" ? "Reason" : "What do you need?"} required={action !== "accept"}>
          <Textarea value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      </Dialog>
    </Dialog>
  );
}
