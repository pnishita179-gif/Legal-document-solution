import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Check, ClipboardCopy, Download, GitCompare, LocateFixed, MessageSquare, RefreshCw, Reply, ShieldCheck, X } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Dialog, EmptyState, Field, Input, Select, Skeleton, Textarea } from "@/components/ui";
import { Disclaimer, ModeBadge, RiskBadge, StatusBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { DraftNote } from "./DraftNote";
import { FilterChip, SearchBox, Segmented } from "@/components/common/FilterChip";
import { useAction } from "@/hooks";
import { CycleHistory, OBJECTION, TRACKING_KEYS } from "@/components/common/tracking";
import type { AgreementDetail, ApprovalChain, Comment, Risk } from "@/types";
import { ApprovalChainView } from "@/components/common/ApprovalChain";
import { catLabel, fileSize, fmtDate, relTime, titleCase } from "@/utils/format";

type Locate = (ids: string[]) => void;

// ---------------------------------------------------------------- overview + metadata
interface Meta { id: string; field_name: string; value: string | null; source_text: string | null; section_ref: string | null; confidence: number | null; verification_status: string; extraction_mode: string; version: number }

export function OverviewTab({ ag, versionId, onLocate, clauseMap }: { ag: AgreementDetail; versionId: string; onLocate: Locate; clauseMap: Record<string, string[]> }) {
  const md = useQuery({ queryKey: ["metadata", versionId], queryFn: () => api.get<Meta[]>(`/documents/${versionId}/metadata`) });
  const ck = useQuery({ queryKey: ["checklist", versionId], queryFn: () => api.get<{ id: string; item: string; category: string; is_mandatory: boolean; status: string; explanation: string; recommendation: string | null; clause_ref: string | null; paragraph_ids: string[]; recommended_clause: { title: string; text: string } | null }[]>(`/documents/${versionId}/checklist`) });
  const [edit, setEdit] = useState<Meta | null>(null);
  const [val, setVal] = useState("");
  const verify = useAction((v: { field: string; status: string; value?: string }) => api.patch(`/documents/${versionId}/metadata/${v.field}`, { status: v.status, value: v.value }),
    { success: "Field verified", invalidate: [["metadata"], ["agreement"]], onSuccess: () => setEdit(null) });
  const [rec, setRec] = useState<{ title: string; text: string } | null>(null);
  return (
    <div className="space-y-4 p-4">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[["Agreement ID", ag.agreement_code], ["Type", ag.agreement_type], ["Counterparty", ag.counterparty || "—"], ["Department", ag.department ?? "—"],
          ["Effective", fmtDate(ag.effective_date)], ["Expiry", `${fmtDate(ag.expiry_date)}${ag.expiry_date && !ag.dates_verified ? " (unverified)" : ""}`],
          ["Notice period", ag.notice_period_days ? `${ag.notice_period_days} days` : "—"], ["Renewal", titleCase(ag.renewal_type) || "—"]].map(([k, v]) => (
          <div key={k} className="rounded-md border bg-white px-3 py-2"><p className="text-[0.6875rem] font-medium uppercase text-slate-400">{k}</p><p className="truncate text-sm font-medium">{v}</p></div>))}
      </div>
      <DraftNote agreementId={ag.id} />
      {ag.request && <Card className="border-indigo-100 bg-indigo-50/40"><CardBody className="py-3 text-[0.8125rem] text-slate-700">
        <p><b>Raised as contract request {ag.request.request_code}</b>{ag.request.requester && <> by {ag.request.requester}</>}
          {ag.request.required_by && <> · needed by <b>{fmtDate(ag.request.required_by)}</b></>}
          {ag.request.contract_value != null && <> · value {ag.request.currency} {ag.request.contract_value.toLocaleString("en-IN")}</>}
          {ag.request.jurisdiction && <> · {ag.request.jurisdiction}</>}</p>
        <p className="mt-1 text-slate-600">{ag.request.purpose}</p></CardBody></Card>}
      {ag.blockers.length > 0 && <Card className="border-amber-200 bg-amber-50/50"><CardBody className="py-3 text-sm text-amber-900"><b>Approval blockers:</b> {ag.blockers.length} item(s) — {ag.blockers.slice(0, 4).map((b) => b.title).join("; ")}</CardBody></Card>}
      <Card>
        <CardHeader title="Extracted information" description="Every value links to its supporting source text. Missing information is shown as not found — never inferred." />
        {md.isLoading ? <CardBody><Skeleton className="h-40" /></CardBody> : (
          <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b bg-slate-50 text-left text-[0.71875rem] uppercase text-slate-500">
            <th className="px-4 py-2">Field</th><th className="px-4 py-2">Value</th><th className="px-4 py-2">Source</th><th className="px-4 py-2">Clause</th><th className="px-4 py-2">Confidence</th><th className="px-4 py-2">Status</th><th className="px-4 py-2" /></tr></thead>
            <tbody>{md.data?.map((m) => (
              <tr key={m.id} className="border-b align-top last:border-0">
                <td className="px-4 py-2.5 font-medium">{titleCase(m.field_name)}</td>
                <td className="max-w-xs px-4 py-2.5">{m.value ?? <span className="italic text-slate-400">Not found</span>}</td>
                <td className="max-w-sm px-4 py-2.5 text-xs text-slate-500">{m.source_text ? `“${m.source_text.slice(0, 160)}${m.source_text.length > 160 ? "…" : ""}”` : "—"}</td>
                <td className="px-4 py-2.5">{m.section_ref && clauseMap[m.section_ref] ? <button className="text-primary hover:underline" onClick={() => onLocate(clauseMap[m.section_ref!])}>{m.section_ref}</button> : m.section_ref ?? "—"}</td>
                <td className="px-4 py-2.5 text-xs">{m.confidence != null ? `${Math.round(m.confidence * 100)}%` : "—"}</td>
                <td className="px-4 py-2.5"><Badge tone={m.verification_status === "verified" || m.verification_status === "corrected" ? "green" : m.verification_status === "not_found" ? "neutral" : "amber"}>{titleCase(m.verification_status)}</Badge></td>
                <td className="px-4 py-2.5">{ag.capabilities.verify && m.value && !["verified", "corrected"].includes(m.verification_status) &&
                  <Button size="sm" variant="ghost" onClick={() => { setEdit(m); setVal(m.value ?? ""); }}>Verify</Button>}</td>
              </tr>))}</tbody></table></div>)}
      </Card>
      <Card>
        <CardHeader title="Missing clause checklist" description="Compared against the approved checklist for this agreement type." />
        <ul className="divide-y">{ck.data?.length === 0 && <EmptyState title="No checklist configured for this agreement type" />}
          {ck.data?.map((c) => (
            <li key={c.id} className="flex flex-wrap items-start justify-between gap-3 px-5 py-3">
              <div className="min-w-0"><p className="text-sm font-medium">{c.item} {c.is_mandatory ? <Badge tone="neutral">Mandatory</Badge> : <Badge>Optional</Badge>}</p>
                <p className="text-xs text-slate-500">{c.explanation}</p>{c.recommendation && <p className="text-xs text-primary">{c.recommendation}</p>}</div>
              <div className="flex items-center gap-2"><StatusBadge status={c.status} />
                {c.paragraph_ids.length > 0 && <Button size="iconSm" variant="ghost" aria-label="Locate" onClick={() => onLocate(c.paragraph_ids)}><LocateFixed /></Button>}
                {c.recommended_clause && <Button size="sm" variant="secondary" onClick={() => setRec(c.recommended_clause)}>Approved clause</Button>}</div>
            </li>))}
        </ul>
      </Card>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={`Verify ${titleCase(edit?.field_name)}`}
        footer={<><Button variant="outlineDanger" onClick={() => edit && verify.mutate({ field: edit.field_name, status: "rejected" })}>Reject value</Button>
          <Button variant="secondary" onClick={() => edit && verify.mutate({ field: edit.field_name, status: "corrected", value: val })} disabled={val === edit?.value}>Save correction</Button>
          <Button onClick={() => edit && verify.mutate({ field: edit.field_name, status: "verified" })}><Check /> Confirm as correct</Button></>}>
        <p className="mb-2 text-xs text-slate-500">Source: “{edit?.source_text}”</p>
        <Field label="Value" hint={edit?.field_name.includes("date") ? "Use YYYY-MM-DD. Verified dates drive contract reminders." : undefined}><Input value={val} onChange={(e) => setVal(e.target.value)} /></Field>
      </Dialog>
      <Dialog open={!!rec} onOpenChange={(o) => !o && setRec(null)} title={rec?.title ?? ""} footer={<Button variant="secondary" onClick={() => { navigator.clipboard.writeText(rec?.text ?? ""); toast.success("Copied"); }}><ClipboardCopy /> Copy</Button>}>
        <p className="whitespace-pre-wrap text-sm">{rec?.text}</p>
      </Dialog>
    </div>
  );
}

// ---------------------------------------------------------------- summary
export function SummaryTab({ versionId, canRegenerate }: { versionId: string; canRegenerate: boolean }) {
  const [type, setType] = useState<"concise" | "detailed">("detailed");
  const q = useQuery({ queryKey: ["summary", versionId, type], queryFn: () => api.get<{ available: boolean; content: Record<string, any>; mode: string; generated_at: string }>(`/documents/${versionId}/summary?summary_type=${type}`) });
  const regen = useAction(() => api.post(`/documents/${versionId}/summary/regenerate`, { summary_type: type }), { success: "Summary regenerated", invalidate: [["summary"]] });
  const c = q.data?.content;
  const asText = () => !c ? "" : Object.entries(c).map(([k, v]) => `${titleCase(k)}:\n${Array.isArray(v) ? v.map((x) => `- ${x}`).join("\n") : typeof v === "object" && v ? Object.entries(v).map(([kk, vv]) => `${kk}: ${(vv as string[]).join("; ")}`).join("\n") : v}`).join("\n\n");
  const exportMd = () => { const blob = new Blob([asText()], { type: "text/markdown" }); const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: "summary.md" }); a.click(); };
  const Section = ({ title, items }: { title: string; items?: string[] }) => items && items.length > 0 ? (
    <div><p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</p><ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">{items.map((x, i) => <li key={i}>{x}</li>)}</ul></div>) : null;
  return (
    <div className="space-y-4 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex rounded-md border bg-white p-0.5">{(["concise", "detailed"] as const).map((t) => <Button key={t} size="sm" variant={type === t ? "secondary" : "ghost"} onClick={() => setType(t)}>{titleCase(t)}</Button>)}</div>
        {q.data?.mode && <ModeBadge mode={q.data.mode} />}<span className="text-xs text-slate-400">{relTime(q.data?.generated_at)}</span>
        <div className="ml-auto flex gap-2">
          <Button size="sm" variant="secondary" onClick={() => { navigator.clipboard.writeText(asText()); toast.success("Summary copied"); }}><ClipboardCopy /> Copy</Button>
          <Button size="sm" variant="secondary" onClick={exportMd}><Download /> Export</Button>
          {canRegenerate && <Button size="sm" variant="secondary" loading={regen.isPending} onClick={() => regen.mutate(undefined)}><RefreshCw /> Regenerate</Button>}
        </div>
      </div>
      <Disclaimer />
      {q.isLoading ? <Skeleton className="h-64" /> : !q.data?.available ? <EmptyState title="Summary not available" description="Processing may still be running." /> : (
        <Card><CardBody className="space-y-4">
          <div><p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Purpose</p><p className="text-sm text-slate-800">{c?.purpose}</p></div>
          <Section title="Parties" items={c?.parties} />
          {(c?.term || c?.contract_value || c?.governing_law) && (
            <div className="grid gap-3 sm:grid-cols-3">
              {([["Term", c?.term], ["Value", c?.contract_value], ["Governing law", c?.governing_law]] as const).map(([k, v]) => (
                <div key={k} className="rounded-lg bg-slate-50 px-3 py-2"><p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-slate-500">{k}</p>
                  <p className="mt-0.5 text-sm text-slate-800">{v ?? "—"}</p></div>))}
            </div>)}
          <Section title="Key deliverables" items={c?.key_deliverables} />
          <div className="grid gap-4 md:grid-cols-2">
            <Section title="Key commercial terms" items={c?.key_commercial_terms} /><Section title="Financial commitments" items={c?.financial_commitments} />
            <Section title="Important dates" items={c?.important_dates} /><Section title="Major contractual risks" items={c?.major_risks} />
            <Section title="Company responsibilities" items={c?.responsibilities?.company} /><Section title="Counterparty responsibilities" items={c?.responsibilities?.counterparty} />
            <Section title="Missing clauses" items={c?.missing_clauses} /><Section title="Legal observations" items={c?.legal_observations} />
          </div>
          <Section title="Recommended next actions" items={c?.next_actions} />
        </CardBody></Card>)}
    </div>
  );
}

// ---------------------------------------------------------------- clauses
export function ClausesTab({ versionId, onLocate }: { versionId: string; onLocate: Locate }) {
  const q = useQuery({ queryKey: ["clauses", versionId], queryFn: () => api.get<{ id: string; clause_ref: string; title: string; category: string; text: string; original_text: string | null; paragraph_ids: string[]; page: number | null }[]>(`/documents/${versionId}/clauses`) });
  const [cat, setCat] = useState("");
  const cats = [...new Set(q.data?.map((c) => c.category) ?? [])];
  return (
    <div className="space-y-3 p-4">
      <FilterChip label="Category" value={cat} onChange={setCat} options={cats.map((c) => ({ value: c, label: catLabel(c) }))} />
      {q.isLoading ? <Skeleton className="h-64" /> : q.data?.filter((c) => !cat || c.category === cat).map((c) => (
        <Card key={c.id}><div className="flex items-start justify-between gap-3 px-4 py-3">
          <div className="min-w-0"><p className="text-sm font-semibold">{c.clause_ref !== "preamble" && `${c.clause_ref}. `}{c.title}</p>
            <div className="mt-1 flex gap-2"><Badge tone="blue">{catLabel(c.category)}</Badge>{c.page && <Badge>Page {c.page}</Badge>}{c.original_text && <Badge tone="amber">Has tracked changes</Badge>}</div>
            <p className="mt-2 whitespace-pre-wrap text-sm text-slate-600">{c.text || <i>Heading only</i>}</p></div>
          <Button size="iconSm" variant="ghost" aria-label="Go to source" onClick={() => onLocate(c.paragraph_ids)}><LocateFixed /></Button></div></Card>))}
    </div>
  );
}

// ---------------------------------------------------------------- risks
export function RiskCard({ r, canVerify, onLocate, compact }: { r: Risk; canVerify: boolean; onLocate?: Locate; compact?: boolean }) {
  const [act, setAct] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [sev, setSev] = useState(r.severity);
  const mut = useAction((v: { action: string; note: string; severity?: string }) => api.patch(`/risks/${r.id}`, v),
    { success: "Finding updated", invalidate: [["risks"], ["agreement"], ["portfolio-risks"]], onSuccess: () => { setAct(null); setNote(""); } });
  return (
    <Card className={r.review_status === "dismissed" ? "opacity-60" : ""}>
      <div className="space-y-2 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2"><RiskBadge level={r.severity} /><p className="text-sm font-semibold">{r.title}</p>
          <StatusBadge status={r.review_status} />{r.is_new_in_version && <Badge tone="red">New in this version</Badge>}<ModeBadge mode={r.origin === "ai" ? "watsonx" : "deterministic"} />
          {r.agreement_title && <span className="text-xs text-slate-500">· {r.agreement_title}</span>}</div>
        {r.clause_text && <blockquote className="border-l-2 border-slate-300 pl-3 text-[0.8125rem] text-slate-600">“{r.clause_text}”</blockquote>}
        {!compact && <div className="grid gap-2 text-[0.8125rem] md:grid-cols-2">
          <p><span className="font-medium text-slate-800">Reason: </span>{r.reason}</p>
          {r.business_impact && <p><span className="font-medium text-slate-800">Business impact: </span>{r.business_impact}</p>}
          {r.policy_reference && <p><span className="font-medium text-slate-800">Policy: </span>{r.policy_reference}</p>}
          {r.recommended_action && <p><span className="font-medium text-slate-800">Recommended: </span>{r.recommended_action}</p>}
        </div>}
        {!compact && r.suggested_clause && <details className="text-[0.8125rem]"><summary className="cursor-pointer text-primary">Suggested alternative clause (approved library)</summary><p className="mt-1 rounded bg-green-50 p-2 text-slate-700">{r.suggested_clause}</p></details>}
        {r.change_note && <p className="text-xs text-amber-700">{r.change_note}</p>}
        {r.reviewer_note && <p className="text-xs text-slate-500">Reviewer note: {r.reviewer_note}</p>}
        <div className="flex flex-wrap items-center gap-1 pt-1">
          {onLocate && (r.source_ref.paragraph_ids?.length ?? 0) > 0 && <Button size="sm" variant="ghost" onClick={() => onLocate(r.source_ref.paragraph_ids!)}><LocateFixed /> Clause {r.source_ref.clause_ref}</Button>}
          {canVerify && <>
            {r.review_status !== "accepted" && <Button size="sm" variant="ghost" onClick={() => mut.mutate({ action: "accept", note: "" })}><Check /> Accept</Button>}
            <Button size="sm" variant="ghost" onClick={() => setAct("modify")}>Modify</Button>
            <Button size="sm" variant="ghost" onClick={() => setAct("escalate")}>Escalate</Button>
            {r.review_status !== "dismissed" ? <Button size="sm" variant="ghost" onClick={() => setAct("dismiss")}><X /> Dismiss</Button>
              : <Button size="sm" variant="ghost" onClick={() => mut.mutate({ action: "reopen", note: "" })}>Reopen</Button>}
          </>}
        </div>
      </div>
      <Dialog open={!!act} onOpenChange={(o) => !o && setAct(null)} title={`${titleCase(act)} finding`} size="sm"
        footer={<><Button variant="secondary" onClick={() => setAct(null)}>Cancel</Button><Button loading={mut.isPending} disabled={act !== "escalate" && note.trim().length < 3}
          onClick={() => act && mut.mutate({ action: act, note, severity: act === "modify" ? sev : undefined })}>Save</Button></>}>
        <div className="space-y-3">
          {act === "modify" && <Field label="Severity"><Select value={sev} onChange={(e) => setSev(e.target.value as Risk["severity"])}><option>High</option><option>Medium</option><option>Low</option></Select></Field>}
          <Field label="Note" required={act !== "escalate"}><Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Explain your decision" /></Field>
        </div>
      </Dialog>
    </Card>
  );
}

export function RisksTab({ versionId, canVerify, onLocate }: { versionId: string; canVerify: boolean; onLocate: Locate }) {
  const q = useQuery({ queryKey: ["risks", versionId], queryFn: () => api.get<{ score: number; level: string | null; breakdown: { title: string; severity: string; weight: number; multiplier: number; contribution: number; status: string }[]; findings: Risk[]; disclaimer: string }>(`/documents/${versionId}/risks`) });
  const [sev, setSev] = useState("");
  const [add, setAdd] = useState(false);
  const [form, setForm] = useState({ title: "", category: "liability", severity: "Medium", reason: "", clause_ref: "", recommended_action: "" });
  const create = useAction(() => api.post(`/documents/${versionId}/risks`, { ...form, clause_ref: form.clause_ref || null }), { success: "Risk added", invalidate: [["risks"], ["agreement"]], onSuccess: () => setAdd(false) });
  const d = q.data;
  return (
    <div className="space-y-4 p-4">
      {q.isLoading ? <Skeleton className="h-40" /> : d && <>
        <Card><CardBody className="grid gap-4 md:grid-cols-3">
          <div><p className="text-xs font-semibold uppercase text-slate-500">Overall risk score</p>
            <p className="mt-1 text-4xl font-semibold">{Math.round(d.score ?? 0)}<span className="text-base text-slate-400">/100</span></p>
            <div className="mt-2"><RiskBadge level={d.level} /></div></div>
          <div className="md:col-span-2"><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Contributing factors</p>
            <ul className="space-y-1.5">{d.breakdown.map((b, i) => (
              <li key={i} className="flex items-center gap-2 text-[0.8125rem]"><span className="w-48 truncate">{b.title}</span>
                <div className="h-2 flex-1 overflow-hidden rounded bg-slate-100"><div className={`h-full ${b.severity === "High" ? "bg-risk-high" : b.severity === "Medium" ? "bg-risk-medium" : "bg-risk-low"} ${b.status === "dismissed" ? "opacity-30" : ""}`} style={{ width: `${Math.min(100, b.contribution * 2.5)}%` }} /></div>
                <span className="w-28 text-right text-xs tabular-nums text-slate-500">{b.weight} × {b.multiplier} = <b>{b.contribution}</b></span></li>))}</ul></div>
        </CardBody></Card>
        <Disclaimer>{d.disclaimer}</Disclaimer>
        <div className="flex items-center gap-2">
          <FilterChip label="Severity" value={sev} onChange={setSev}
            options={[{ value: "High", label: "High", dot: "#B4473C" }, { value: "Medium", label: "Medium", dot: "#C48B2E" }, { value: "Low", label: "Low", dot: "#3D8B66" }]} />
          {canVerify && <Button size="sm" variant="secondary" className="ml-auto" onClick={() => setAdd(true)}>Add manual finding</Button>}
        </div>
        <div className="space-y-3">{d.findings.filter((f) => !sev || f.severity === sev).map((r) => <RiskCard key={r.id} r={r} canVerify={canVerify} onLocate={onLocate} />)}
          {d.findings.length === 0 && <EmptyState title="No risks identified" description="No configured rule matched. Reviewers can still add manual findings." />}</div>
      </>}
      <Dialog open={add} onOpenChange={setAdd} title="Add manual risk finding" footer={<><Button variant="secondary" onClick={() => setAdd(false)}>Cancel</Button><Button loading={create.isPending} disabled={!form.title || !form.reason} onClick={() => create.mutate(undefined)}>Add</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2"><Field label="Title" required><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field></div>
          <Field label="Category"><Input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} /></Field>
          <Field label="Severity"><Select value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}><option>High</option><option>Medium</option><option>Low</option></Select></Field>
          <Field label="Clause reference"><Input value={form.clause_ref} onChange={(e) => setForm({ ...form, clause_ref: e.target.value })} placeholder="e.g. 6" /></Field>
          <div className="sm:col-span-2"><Field label="Reason" required><Textarea value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} /></Field></div>
          <div className="sm:col-span-2"><Field label="Recommended action"><Textarea value={form.recommended_action} onChange={(e) => setForm({ ...form, recommended_action: e.target.value })} /></Field></div>
        </div>
      </Dialog>
    </div>
  );
}

// ---------------------------------------------------------------- comments
function CommentItem({ c, onLocate, canComment }: { c: Comment; onLocate: Locate; canComment: boolean }) {
  const [reply, setReply] = useState("");
  const [open, setOpen] = useState(false);
  const send = useAction(() => api.post(`/comments/${c.id}/replies`, { text: reply }), { success: "Reply posted", invalidate: [["comments"]], onSuccess: () => { setReply(""); setOpen(false); } });
  const mark = useAction(() => api.post(`/comments/${c.id}/objection`), { success: "Now tracked as an objection", invalidate: TRACKING_KEYS });
  return (
    <Card><div className="space-y-2 px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-slate-100 text-[0.6875rem] font-semibold">{c.initials ?? "?"}</span>
        <p className="text-sm font-medium">{c.author}</p>{c.department && <span className="text-xs text-slate-500">{c.department}</span>}
        <span className="text-xs text-slate-400">{c.commented_at ? fmtDate(c.commented_at, true) : "date unknown"}</span>
        <Badge tone={c.source === "word" ? "blue" : "purple"}>{c.source === "word" ? "Word comment" : "App comment"}</Badge>
        <Badge tone={c.word_status === "resolved" ? "green" : c.word_status === "open" ? "neutral" : "amber"}>Word: {c.word_status}</Badge>
        {c.in_table && <Badge>In table</Badge>}{c.carried_from_id && <Badge>Carried from earlier version</Badge>}
        {c.version_number && <Badge>v{c.version_number}</Badge>}
        {c.objection && <Badge tone={OBJECTION[c.objection.status].tone}>Objection: {OBJECTION[c.objection.status].label.toLowerCase()}</Badge>}
      </div>
      <p className="text-sm text-slate-800">{c.text}</p>
      {c.referenced_text && <button onClick={() => onLocate(c.paragraph_ids)} className="block w-full rounded bg-yellow-50 px-3 py-1.5 text-left text-[0.8125rem] text-slate-600 hover:bg-yellow-100">
        <span className="font-medium text-yellow-800">On: </span>“{c.referenced_text.slice(0, 220)}”{c.clause_ref && <span className="ml-1 text-xs text-slate-400">· clause {c.clause_ref}</span>}</button>}
      {c.unknown_fields.length > 0 && <p className="text-xs text-amber-700">Unknown in source file: {c.unknown_fields.join(", ")}</p>}
      {(c.replies?.length ?? 0) + (c.app_replies?.length ?? 0) > 0 && (
        <ul className="ml-4 space-y-2 border-l-2 pl-3">
          {c.replies?.map((r) => <li key={r.id} className="text-[0.8125rem]"><b>{r.author}</b> <span className="text-xs text-slate-400">{fmtDate(r.commented_at, true)} · Word reply</span><p>{r.text}</p></li>)}
          {c.app_replies?.map((r) => <li key={r.id} className="text-[0.8125rem]"><b>{r.author}</b> <span className="text-xs text-slate-400">{relTime(r.created_at)}</span><p>{r.text}</p></li>)}
        </ul>)}
      {canComment && (open ? (
        <div className="flex gap-2"><Input value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Write a reply" autoFocus /><Button size="sm" disabled={!reply.trim()} loading={send.isPending} onClick={() => send.mutate(undefined)}>Reply</Button></div>
      ) : <div className="flex gap-1"><Button size="sm" variant="ghost" onClick={() => setOpen(true)}><Reply /> Reply</Button>
        {c.can_mark_objection && <Button size="sm" variant="ghost" loading={mark.isPending} onClick={() => mark.mutate(undefined)}>Track as objection</Button>}</div>)}
    </div></Card>
  );
}

export function CommentsTab({ versionId, onLocate, canComment }: { versionId: string; onLocate: Locate; canComment: boolean }) {
  const [reviewer, setReviewer] = useState("");
  const [q, setQ] = useState("");
  const [ws, setWs] = useState("");
  const [all, setAll] = useState(false);
  const r = useQuery({ queryKey: ["comments", versionId, reviewer, q, ws, all], queryFn: () => api.get<{ items: Comment[]; reviewers: string[] }>(`/documents/${versionId}/comments?reviewer=${encodeURIComponent(reviewer)}&q=${encodeURIComponent(q)}&word_status=${ws}&all_versions=${all}`) });
  return (
    <div className="space-y-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <SearchBox className="w-60" value={q} onChange={setQ} placeholder="Search comments" />
        <FilterChip label="Reviewer" value={reviewer} onChange={setReviewer} options={(r.data?.reviewers ?? []).map((x) => ({ value: x, label: x }))} />
        <FilterChip label="Word status" value={ws} onChange={setWs} options={[{ value: "open", label: "Open" }, { value: "resolved", label: "Resolved" }, { value: "unknown", label: "Unknown" }]} />
        <Segmented label="Versions" value={all ? "all" : "this"} onChange={(v) => setAll(v === "all")} options={[["this", "This version"], ["all", "All versions"]]} />
      </div>
      {r.isLoading ? <Skeleton className="h-40" /> : r.data?.items.length === 0 ? <EmptyState icon={<MessageSquare className="h-6 w-6" />} title="No comments" description="Word comments are extracted automatically from DOCX uploads. Hover a paragraph in the viewer to add one." />
        : r.data?.items.map((c) => <CommentItem key={c.id} c={c} onLocate={onLocate} canComment={canComment} />)}
    </div>
  );
}

// ---------------------------------------------------------------- tracked changes
interface TC { id: string; revision_id: string | null; change_type: string; text: string; author: string; changed_at: string | null; paragraph_id: string | null; paragraph_original: string | null; paragraph_revised: string | null; clause_ref: string | null; in_table: boolean; format_details: Record<string, string[]> | null; is_significant: boolean; ai_impact: { explanation: string; mode: string } | null; unknown_fields: string[] }
export function TrackChangesTab({ versionId, onLocate }: { versionId: string; onLocate: Locate }) {
  const [f, setF] = useState({ author: "", change_type: "", clause_ref: "" });
  const [view, setView] = useState<"list" | "original" | "revised">("list");
  const q = useQuery({ queryKey: ["tracked", versionId, f], queryFn: () => api.get<{ items: TC[]; authors: string[]; clauses: string[]; types: string[]; original_text: string; revised_text: string; note: string }>(`/documents/${versionId}/tracked-changes?${new URLSearchParams(f)}`) });
  const d = q.data;
  return (
    <div className="space-y-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <FilterChip label="Reviewer" value={f.author} onChange={(v) => setF({ ...f, author: v })} options={(d?.authors ?? []).map((a) => ({ value: a, label: a }))} />
        <FilterChip label="Change type" value={f.change_type} onChange={(v) => setF({ ...f, change_type: v })} options={(d?.types ?? []).map((a) => ({ value: a, label: titleCase(a) }))} />
        <FilterChip label="Clause" value={f.clause_ref} onChange={(v) => setF({ ...f, clause_ref: v })} options={(d?.clauses ?? []).map((a) => ({ value: a, label: a }))} />
        <div className="ml-auto flex rounded-md border bg-white p-0.5">{(["list", "original", "revised"] as const).map((v) => <Button key={v} size="sm" variant={view === v ? "secondary" : "ghost"} onClick={() => setView(v)}>{v === "list" ? "Changes" : `${titleCase(v)} text`}</Button>)}</div>
      </div>
      {d && <p className="rounded-md bg-slate-100 px-3 py-2 text-xs text-slate-600">{d.note}</p>}
      {view !== "list" ? <Card><CardBody><pre className="whitespace-pre-wrap font-sans text-sm text-slate-700">{view === "original" ? d?.original_text : d?.revised_text}</pre></CardBody></Card>
        : q.isLoading ? <Skeleton className="h-40" /> : d?.items.length === 0 ? <EmptyState title="No tracked changes retained in this file" description="Revisions accepted or rejected before upload cannot be recovered. Use Version Comparison for inferred differences." />
        : d?.items.map((t) => (
          <Card key={t.id}><div className="space-y-2 px-4 py-3">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={t.change_type === "insertion" || t.change_type === "move_to" ? "green" : t.change_type === "deletion" || t.change_type === "move_from" ? "red" : "neutral"}>{titleCase(t.change_type)}</Badge>
              <span className="text-sm font-medium">{t.author}</span><span className="text-xs text-slate-400">{fmtDate(t.changed_at, true)}</span>
              {t.clause_ref && <Badge>Clause {t.clause_ref}</Badge>}{t.is_significant && <Badge tone="amber">Significant</Badge>}<Badge>Retained in file</Badge>
              {t.revision_id && <span className="text-[0.6875rem] text-slate-400">rev #{t.revision_id}</span>}
              {t.paragraph_id && <Button size="iconSm" variant="ghost" className="ml-auto" aria-label="Locate" onClick={() => onLocate([t.paragraph_id!])}><LocateFixed /></Button>}
            </div>
            <p className="text-sm"><span className={t.change_type.includes("del") || t.change_type === "move_from" ? "del" : t.change_type.includes("ins") || t.change_type === "move_to" ? "ins" : ""}>{t.text}</span></p>
            {t.format_details && <p className="text-xs text-slate-500">Formatting: {(t.format_details.previous ?? []).join(", ") || "none"} → {(t.format_details.current ?? []).join(", ") || "none"}</p>}
            {t.paragraph_original !== t.paragraph_revised && <div className="grid gap-2 text-xs md:grid-cols-2"><p className="rounded bg-red-50/60 p-2"><b>Original:</b> {t.paragraph_original || "∅"}</p><p className="rounded bg-green-50/60 p-2"><b>Revised:</b> {t.paragraph_revised || "∅"}</p></div>}
            {t.ai_impact && <p className="flex items-start gap-2 text-[0.8125rem] text-slate-700"><ModeBadge mode={t.ai_impact.mode} />{t.ai_impact.explanation}</p>}
          </div></Card>))}
    </div>
  );
}

// ---------------------------------------------------------------- versions
export function VersionsTab({ ag, onSelect, selected }: { ag: AgreementDetail; onSelect: (id: string) => void; selected: string }) {
  const nav = useNavigate();
  const dl = async (vid: string) => { const r = await api.get<{ url: string }>(`/agreements/${ag.id}/versions/${vid}/download`); window.open(r.url, "_blank", "noopener"); };
  return (
    <div className="space-y-3 p-4">
      {ag.capabilities.upload && <Button variant="secondary" onClick={() => nav(`/upload?agreement=${ag.id}`)}>Upload revised version</Button>}
      <ol className="relative space-y-3 border-l-2 border-slate-200 pl-6">{[...ag.versions].reverse().map((v) => (
        <li key={v.id} className="relative"><span className={`absolute -left-[31px] top-4 h-3 w-3 rounded-full border-2 border-white ${v.id === ag.current_version_id ? "bg-primary" : "bg-slate-300"}`} />
          <Card className={v.id === selected ? "border-primary" : ""}><div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
            <div><p className="text-sm font-semibold">v{v.version_number} · {v.label} {v.id === ag.current_version_id && <Badge tone="blue">Current</Badge>} {v.is_demo && <Badge tone="amber">Demo</Badge>}</p>
              <p className="text-xs text-slate-500">{v.file_name} · {v.file_kind.toUpperCase()} · {fileSize(v.size_bytes)} · {fmtDate(v.created_at, true)}{v.ocr_used && " · OCR"}</p>
              {v.change_note && <p className="mt-1 text-[0.8125rem] text-slate-600">{v.change_note}</p>}
              <p className="mt-1 font-mono text-[0.65625rem] text-slate-400">SHA-256 {v.sha256.slice(0, 16)}… (original preserved)</p></div>
            <div className="flex flex-wrap items-center gap-2"><StatusBadge status={v.processing_status} />{v.risk_score != null && <span className="text-xs">Risk {Math.round(v.risk_score)}</span>}
              <Button size="sm" variant="secondary" onClick={() => onSelect(v.id)}>View</Button>
              {ag.capabilities && <Button size="sm" variant="ghost" onClick={() => dl(v.id)}><Download /></Button>}
              {v.version_number > 1 && <Button size="sm" variant="ghost" onClick={() => nav(`/comparison?agreement=${ag.id}&base=${ag.versions.find((x) => x.version_number === v.version_number - 1)?.id}&target=${v.id}`)}><GitCompare /> Compare</Button>}
            </div></div></Card></li>))}
      </ol>
    </div>
  );
}

// ---------------------------------------------------------------- template comparison
export function TemplateTab({ versionId }: { versionId: string }) {
  const q = useQuery({ queryKey: ["template-cmp", versionId], queryFn: () => api.get<{ template: { name: string; version: number } | null; items: { id: string; deviation_type: string; category: string; template_clause_ref: string | null; actual_clause_ref: string | null; template_text: string | null; actual_text: string | null; similarity: number | null; explanation: string; recommended_action: string; requires_legal_approval: boolean; mode: string }[] }>(`/documents/${versionId}/template-comparison`) });
  const rerun = useAction(() => api.post(`/template-comparisons?version_id=${versionId}`), { success: (r: any) => `${r.deviations} deviation(s) found`, invalidate: [["template-cmp"]] });
  if (q.isLoading) return <Skeleton className="m-4 h-40" />;
  if (!q.data?.template) return <EmptyState title="No approved template for this agreement type" description="A Legal Admin can upload and approve one under Standard Templates." />;
  return (
    <div className="space-y-3 p-4">
      <div className="flex items-center gap-2"><p className="text-sm">Compared with <b>{q.data.template.name}</b> v{q.data.template.version}</p><Button size="sm" variant="secondary" className="ml-auto" loading={rerun.isPending} onClick={() => rerun.mutate(undefined)}><RefreshCw /> Re-run</Button></div>
      {q.data.items.length === 0 && <EmptyState title="No deviations" />}
      {q.data.items.map((d) => (
        <Card key={d.id}><div className="space-y-2 px-4 py-3">
          <div className="flex flex-wrap items-center gap-2"><Badge tone={d.deviation_type === "missing_mandatory" ? "red" : d.deviation_type === "additional" ? "blue" : "amber"}>{titleCase(d.deviation_type)}</Badge>
            <span className="text-sm font-medium">{catLabel(d.category)}</span>{d.requires_legal_approval && <Badge tone="red" dot={false}><ShieldCheck className="h-3 w-3 text-risk-high" />Legal approval required</Badge>}<ModeBadge mode={d.mode} />
            {d.similarity != null && <span className="text-xs text-slate-400">{Math.round(d.similarity * 100)}% similar</span>}</div>
          <div className="grid gap-2 md:grid-cols-2">
            <div><p className="mb-1 text-[0.6875rem] font-semibold uppercase text-slate-500">Standard {d.template_clause_ref && `(${d.template_clause_ref})`}</p><p className="rounded bg-slate-50 p-2 text-[0.8125rem]">{d.template_text ?? "—"}</p></div>
            <div><p className="mb-1 text-[0.6875rem] font-semibold uppercase text-slate-500">This agreement {d.actual_clause_ref && `(${d.actual_clause_ref})`}</p><p className="rounded bg-slate-50 p-2 text-[0.8125rem]">{d.actual_text ?? <i>Absent</i>}</p></div>
          </div>
          <p className="text-[0.8125rem] text-slate-700">{d.explanation}</p><p className="text-[0.8125rem] text-primary">{d.recommended_action}</p>
        </div></Card>))}
    </div>
  );
}

// ---------------------------------------------------------------- approvals & activity
export function ApprovalsTab({ agreementId }: { agreementId: string }) {
  const chain = useQuery({ queryKey: ["approval-chain", agreementId], queryFn: () => api.get<ApprovalChain>(`/agreements/${agreementId}/approval-chain`) });
  const q = useQuery({ queryKey: ["approvals", agreementId], queryFn: () => api.get<{ id: string; at: string; actor: string; action: string; from_status: string | null; to_status: string | null; comment: string; warnings: unknown[]; is_system: boolean; version: number | null }[]>(`/agreements/${agreementId}/approvals`) });
  return (
    <div className="space-y-4 p-4">
      <Card><CardBody>
        <p className="mb-1 text-sm font-semibold">Approval chain</p>
        <p className="mb-3 text-xs text-slate-500">Finance and the business owner sign off; then the Legal Head gives the final approval.
          {chain.data && chain.data.waiting_for.length > 0 && <> Waiting for: <b>{chain.data.waiting_for.join(", ")}</b>.</>}</p>
        {chain.data ? <ApprovalChainView agreementId={agreementId} chain={chain.data} /> : <Skeleton className="h-20" />}
      </CardBody></Card>
      <CycleHistory agreementId={agreementId} />
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">History</p>
      <ol className="relative space-y-4 border-l-2 border-slate-200 pl-6">{q.data?.map((r) => (
      <li key={r.id} className="relative"><span className={`absolute -left-[31px] top-1 h-3 w-3 rounded-full border-2 border-white ${r.action === "approved" || r.action === "signoff" ? "bg-risk-low" : r.action === "rejected" ? "bg-risk-high" : r.action === "changes_requested" ? "bg-risk-medium" : "bg-primary"}`} />
        <div className="flex flex-wrap items-center gap-2 text-sm"><b>{r.actor}</b>{r.is_system && <Badge>System</Badge>}<span className="text-slate-600">{r.action === "signoff" ? "Sign-off" : titleCase(r.action)}</span>
          {r.from_status && r.to_status && r.from_status !== r.to_status && <span className="flex items-center gap-1"><StatusBadge status={r.from_status} />→<StatusBadge status={r.to_status} /></span>}
          {r.version && <Badge>v{r.version}</Badge>}<span className="text-xs text-slate-400">{fmtDate(r.at, true)}</span></div>
        {r.comment && <p className="mt-1 text-[0.8125rem] text-slate-600">{r.comment}</p>}
        {r.warnings.length > 0 && <p className="mt-1 text-xs text-amber-700">Proceeded with {r.warnings.length} open warning(s)</p>}
      </li>))}{q.data?.length === 0 && <EmptyState title="No workflow history yet" />}</ol></div>
  );
}

export function ActivityTab({ agreementId }: { agreementId: string }) {
  const q = useQuery({ queryKey: ["activity", agreementId], queryFn: () => api.get<{ kind: string; at: string; actor: string; action: string; details: Record<string, unknown> }[]>(`/agreements/${agreementId}/activity`) });
  return (
    <div className="p-4"><Card><ul className="divide-y">{q.data?.map((a, i) => (
      <li key={i} className="flex flex-wrap items-center gap-3 px-4 py-2.5 text-sm"><span className="w-40 shrink-0 text-xs text-slate-400">{fmtDate(a.at, true)}</span><b>{a.actor}</b>
        <span className="text-slate-600">{titleCase(a.action.replace(/\./g, " "))}</span>
        <span className="truncate text-xs text-slate-400">{Object.entries(a.details ?? {}).filter(([, v]) => v !== null && typeof v !== "object").slice(0, 4).map(([k, v]) => `${k}: ${v}`).join(" · ")}</span></li>))}
      {q.data?.length === 0 && <EmptyState title="No activity" />}</ul></Card></div>
  );
}
