import { Fragment, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, History, LocateFixed, ShieldCheck, Users } from "lucide-react";
import { Badge, Button, Card, CardHeader, Dialog, EmptyState, Field, Input, Select, Skeleton, Textarea } from "@/components/ui";
import { Confidence, ModeBadge, ResolutionBadge } from "@/components/common/domain";
import { FilterChip } from "@/components/common/FilterChip";
import { api } from "@/services/api";
import { useAction, useUsers } from "@/hooks";
import type { Conflict, Resolution } from "@/types";
import { fmtDate, relTime } from "@/utils/format";

export const RES_STATUSES = ["Addressed", "Partially Addressed", "Unresolved", "Reopened", "Conflicting Feedback", "Requires Verification"];

interface ResData { items: Resolution[]; summary: Record<string, number>; evaluated_version: number; reviewers: string[]; conflicts: Conflict[]; notes: string[] }

export function useResolutions(agreementId?: string, versionId?: string) {
  return useQuery({
    queryKey: ["resolutions", agreementId, versionId], enabled: !!agreementId,
    queryFn: () => api.get<ResData>(`/comment-resolutions?agreement_id=${agreementId}${versionId ? `&version_id=${versionId}` : ""}`),
  });
}

function HistoryDialog({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { data } = useQuery({ queryKey: ["res-history", id], enabled: !!id, queryFn: () => api.get<{ at: string; version: number; status: string; source: string; reason: string | null; actor: string | null }[]>(`/comment-resolutions/${id}/history`) });
  return (
    <Dialog open={!!id} onOpenChange={(o) => !o && onClose()} title="Resolution history across versions" size="lg">
      <ol className="space-y-3">{data?.map((h, i) => (
        <li key={i} className="flex gap-3"><span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-primary" />
          <div className="text-sm"><div className="flex flex-wrap items-center gap-2"><Badge>v{h.version}</Badge><ResolutionBadge status={h.status} />
            <Badge tone={h.source === "human" ? "dark" : "neutral"}>{h.source === "human" ? `Human · ${h.actor ?? ""}` : "AI proposal"}</Badge><span className="text-xs text-slate-400">{fmtDate(h.at, true)}</span></div>
            {h.reason && <p className="mt-1 text-slate-600">{h.reason}</p>}</div></li>))}
      </ol>
    </Dialog>
  );
}

export function ConflictsPanel({ conflicts, canEdit }: { conflicts: Conflict[]; canEdit: boolean }) {
  const { data: users } = useUsers();
  const [msg, setMsg] = useState<Record<string, string>>({});
  const [agreed, setAgreed] = useState<Record<string, string>>({});
  const upd = useAction((v: { id: string; body: Record<string, unknown> }) => api.patch(`/feedback-conflicts/${v.id}`, v.body), { success: "Conflict updated", invalidate: [["resolutions"]] });
  if (!conflicts.length) return null;
  return (
    <Card className="border-violet-200">
      <CardHeader title={<span className="flex items-center gap-2"><Users className="h-4 w-4 text-violet-600" />Conflicting reviewer feedback</span>}
        description="The system flags differing instructions but never decides which stakeholder takes priority." />
      <div className="divide-y">{conflicts.map((c) => (
        <div key={c.id} className="space-y-3 p-5">
          <div className="flex flex-wrap items-center gap-2"><Badge tone="purple">{c.topic}</Badge><Badge tone={c.status === "open" ? "amber" : "green"}>{c.status}</Badge></div>
          <div className="grid gap-2 md:grid-cols-2">{c.positions.map((p) => (
            <div key={p.comment_id} className="rounded-md border bg-slate-50 p-3 text-sm"><p className="font-medium">{p.author} <span className="font-normal text-slate-500">{p.department && `· ${p.department}`}</span></p>
              <p className="mt-1 text-slate-700">“{p.text}”</p><p className="mt-1 text-xs text-slate-500">Requests: <b>{p.requested}</b></p></div>))}</div>
          {c.discussion.length > 0 && <ul className="space-y-1 rounded-md bg-slate-50 p-3 text-sm">{c.discussion.map((d, i) => <li key={i}><b>{d.author}</b>: {d.text} <span className="text-xs text-slate-400">{relTime(d.at)}</span></li>)}</ul>}
          {c.agreed_requirement && <p className="text-sm"><b>Agreed requirement:</b> {c.agreed_requirement}</p>}
          {canEdit && c.status === "open" && (
            <div className="grid gap-2 md:grid-cols-3">
              <Select aria-label="Owner" value={c.owner_id ?? ""} onChange={(e) => upd.mutate({ id: c.id, body: { owner_id: e.target.value } })}>
                <option value="">Assign owner…</option>{users?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>
              <div className="flex gap-2 md:col-span-2"><Input placeholder="Add to discussion" value={msg[c.id] ?? ""} onChange={(e) => setMsg({ ...msg, [c.id]: e.target.value })} />
                <Button variant="secondary" disabled={!msg[c.id]} onClick={() => { upd.mutate({ id: c.id, body: { message: msg[c.id] } }); setMsg({ ...msg, [c.id]: "" }); }}>Post</Button></div>
              <div className="flex gap-2 md:col-span-3"><Input placeholder="Final agreed requirement (e.g. 45 days approved by Finance & Procurement)" value={agreed[c.id] ?? ""} onChange={(e) => setAgreed({ ...agreed, [c.id]: e.target.value })} />
                <Button disabled={!agreed[c.id]} onClick={() => upd.mutate({ id: c.id, body: { agreed_requirement: agreed[c.id], resolve: true } })}>Record & resolve</Button></div>
            </div>)}
        </div>))}</div>
    </Card>
  );
}

export default function ResolutionTable({ agreementId, versionId, canOverride, onLocate }: { agreementId: string; versionId?: string; canOverride: boolean; onLocate?: (ids: string[]) => void }) {
  const q = useResolutions(agreementId, versionId);
  const [status, setStatus] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [hist, setHist] = useState<string | null>(null);
  const [ov, setOv] = useState<Resolution | null>(null);
  const [ovStatus, setOvStatus] = useState("Addressed");
  const [ovReason, setOvReason] = useState("");
  const override = useAction((v: { id: string; status: string; reason: string }) => api.post(`/comment-resolutions/${v.id}/override`, { status: v.status, reason: v.reason }),
    { success: "Human verification recorded", invalidate: [["resolutions"], ["agreement"]], onSuccess: () => { setOv(null); setOvReason(""); } });
  const rerun = useAction(() => api.post(`/comment-resolutions/run?agreement_id=${agreementId}`), { success: "Resolution re-evaluated", invalidate: [["resolutions"]] });

  if (q.isLoading) return <Skeleton className="h-64" />;
  const d = q.data;
  if (!d) return null;
  const items = d.items.filter((i) => (!status || i.effective_status === status) && (!reviewer || i.reviewer === reviewer));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {RES_STATUSES.map((s) => (
          <button key={s} onClick={() => setStatus(status === s ? "" : s)} className={`rounded-md border px-3 py-1.5 text-left ${status === s ? "border-primary bg-primary-soft" : "bg-white"}`}>
            <p className="text-lg font-semibold">{d.summary[s] ?? 0}</p><p className="text-[0.6875rem] text-slate-500">{s}</p></button>))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <FilterChip label="Reviewer" value={reviewer} onChange={setReviewer} options={d.reviewers.map((r) => ({ value: r, label: r }))} />
        <span className="text-xs text-slate-500">Evaluated against v{d.evaluated_version}</span>
        {canOverride && <Button variant="ghost" size="sm" className="ml-auto" loading={rerun.isPending} onClick={() => rerun.mutate(undefined)}>Re-run evaluation</Button>}
      </div>
      <ConflictsPanel conflicts={d.conflicts} canEdit={canOverride} />
      <Card className="overflow-x-auto">
        {items.length === 0 ? <EmptyState title="No reviewer comments to evaluate" description="Upload a DOCX with Word comments, or add comments in the document viewer." /> : (
          <table className="w-full min-w-[1100px] text-sm">
            <thead><tr className="border-b bg-slate-50 text-left text-[0.71875rem] font-medium uppercase tracking-wide text-slate-500">
              <th className="w-8 px-3 py-2" /><th className="px-3 py-2">Reviewer</th><th className="px-3 py-2">Original comment</th><th className="px-3 py-2">Requested modification</th>
              <th className="px-3 py-2">AI status</th><th className="px-3 py-2">Confidence</th><th className="px-3 py-2">Word status</th><th className="px-3 py-2">Human verification</th><th className="sticky right-0 border-l bg-slate-50 px-3 py-2">Actions</th></tr></thead>
            <tbody>{items.map((r) => (
              <Fragment key={r.id}>
                <tr className="border-b align-top hover:bg-slate-50/60">
                  <td className="px-3 py-3"><button onClick={() => setOpen(open === r.id ? null : r.id)} aria-label="Expand">{open === r.id ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}</button></td>
                  <td className="px-3 py-3"><p className="font-medium">{r.reviewer}</p><p className="text-xs text-slate-500">{r.department ?? "—"} · v{r.origin_version}</p>
                    {r.is_new_observation && r.origin_version > 1 && <Badge tone="blue" className="mt-1">New observation</Badge>}</td>
                  <td className="max-w-[240px] px-3 py-3 text-slate-700">“{r.original_comment}”<p className="mt-1 text-xs text-slate-400">Clause {r.original_clause_ref ?? "—"}</p></td>
                  <td className="max-w-[200px] px-3 py-3 text-slate-700">{r.requested_modification}</td>
                  <td className="px-3 py-3"><ResolutionBadge status={r.ai_status} /><div className="mt-1"><ModeBadge mode={r.mode} /></div></td>
                  <td className="px-3 py-3"><Confidence value={r.confidence} /></td>
                  <td className="px-3 py-3"><Badge>{r.word_status.replace("_", " ")}</Badge></td>
                  <td className="px-3 py-3">{r.human_status ? <div><Badge tone="dark" dot={false}><ShieldCheck className="h-3 w-3" />{r.human_status}</Badge><p className="mt-1 max-w-[180px] text-xs text-slate-500">{r.human_reason}</p></div> : <span className="text-xs text-slate-400">Not verified</span>}</td>
                  <td className="sticky right-0 border-l bg-white px-3 py-3 shadow-[-6px_0_8px_-6px_rgba(15,23,42,0.12)]"><div className="flex flex-col items-start gap-1">
                    {canOverride && <Button size="sm" variant="secondary" onClick={() => { setOv(r); setOvStatus(r.ai_status); }}>Verify / override</Button>}
                    <Button size="sm" variant="ghost" onClick={() => setHist(r.id)}><History /> History</Button>
                    {onLocate && r.paragraph_ids.length > 0 && <Button size="sm" variant="ghost" onClick={() => onLocate(r.paragraph_ids)}><LocateFixed /> Source</Button>}
                  </div></td>
                </tr>
                {open === r.id && (
                  <tr className="border-b bg-slate-50/60"><td colSpan={9} className="px-6 py-4">
                    <div className="grid gap-4 lg:grid-cols-3">
                      <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Original clause (v{r.origin_version} · {r.original_clause_ref ?? "—"})</p><p className="whitespace-pre-wrap rounded border bg-white p-3 text-sm">{r.original_clause ?? "Not anchored to a clause"}</p></div>
                      <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Revised clause (v{r.evaluated_version} · {r.revised_clause_ref ?? "—"})</p><p className="whitespace-pre-wrap rounded border bg-white p-3 text-sm">{r.revised_clause ?? "No corresponding clause found"}</p></div>
                      <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">AI explanation & evidence</p><p className="text-sm text-slate-700">{r.ai_explanation}</p>
                        {r.evidence.map((e, i) => <blockquote key={i} className="mt-2 border-l-2 border-primary/50 pl-3 text-xs text-slate-600">{e.version} · clause {e.clause_ref ?? "—"}: “{e.quote}”</blockquote>)}</div>
                    </div>
                  </td></tr>)}
              </Fragment>))}
            </tbody>
          </table>)}
      </Card>
      <ul className="list-inside list-disc text-xs text-slate-500">{d.notes.map((n) => <li key={n}>{n}</li>)}</ul>
      <HistoryDialog id={hist} onClose={() => setHist(null)} />
      <Dialog open={!!ov} onOpenChange={(o) => !o && setOv(null)} title="Human verification" description="Your decision is recorded separately from the AI proposal, with a mandatory reason."
        footer={<><Button variant="secondary" onClick={() => setOv(null)}>Cancel</Button><Button disabled={ovReason.trim().length < 5} loading={override.isPending} onClick={() => ov && override.mutate({ id: ov.id, status: ovStatus, reason: ovReason })}>Save verification</Button></>}>
        <div className="space-y-3">
          <p className="text-sm text-slate-600">“{ov?.original_comment}” — AI proposed <ResolutionBadge status={ov?.ai_status ?? ""} /></p>
          <Field label="Verified status"><Select value={ovStatus} onChange={(e) => setOvStatus(e.target.value)}>{RES_STATUSES.map((s) => <option key={s}>{s}</option>)}</Select></Field>
          <Field label="Reason" required><Textarea value={ovReason} onChange={(e) => setOvReason(e.target.value)} placeholder="e.g. Confirmed with Finance that 30-day term is reflected in clause 5.1" /></Field>
        </div>
      </Dialog>
    </div>
  );
}
