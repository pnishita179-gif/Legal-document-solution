import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink, GitCompare, Link2, Loader2, Save, ShieldAlert, Trash2, Upload } from "lucide-react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Input, Select, Skeleton } from "@/components/ui";
import { StatusBadge } from "@/components/common/domain";
import { BrandPicker, TypeOptions } from "@/components/common/pharma";
import { api } from "@/services/api";
import { useAction, useTaxonomy } from "@/hooks";
import { AgreementPicker } from "@/components/common/AgreementPicker";
import type { AgreementDetail } from "@/types";
import { fmtDate } from "@/utils/format";

/* ------------------------------------------------------------------ pharma details */
export function DetailsTab({ ag }: { ag: AgreementDetail }) {
  const { data: tax } = useTaxonomy();
  const init = () => ({ agreement_type: ag.agreement_type, brands: ag.brands, molecule: ag.molecule, therapy_area: ag.therapy_area ?? "",
    plant: ag.plant ?? "", counterparty_role: ag.counterparty_role ?? "", counterparty: ag.counterparty });
  const [f, setF] = useState(init);
  useEffect(() => setF(init()), [ag.id, ag.updated_at]); // eslint-disable-line react-hooks/exhaustive-deps
  const family = tax?.families.find((x) => x.types.includes(f.agreement_type))?.name ?? "Not classified";
  const save = useAction(() => api.patch(`/agreements/${ag.id}`, { ...f, therapy_area: f.therapy_area || null, plant: f.plant || null,
    counterparty_role: f.counterparty_role || null }), { success: "Details saved", invalidate: [["agreement"], ["agreements"]] });
  const ro = !ag.capabilities.edit;
  return (
    <div className="mx-auto max-w-3xl p-4 sm:p-6">
      <Card className="p-5">
        <div className="mb-4">
          <h3 className="text-sm font-semibold text-slate-900">Document details</h3>
          <p className="text-xs text-slate-500">The system fills these on upload from the document and the brand list. Correct anything it got wrong; your changes are kept.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Document type"><Select disabled={ro} value={f.agreement_type} onChange={(e) => setF({ ...f, agreement_type: e.target.value })}><TypeOptions /></Select></Field>
          <Field label="Family"><Input value={family} readOnly disabled /></Field>
          <div className="sm:col-span-2"><Field label="Brand(s)">{ro ? <p className="text-sm">{f.brands.join(", ") || "—"}</p> : <BrandPicker value={f.brands} onChange={(brands) => setF({ ...f, brands })} />}</Field></div>
          <Field label="Molecule"><Input disabled={ro} value={f.molecule} onChange={(e) => setF({ ...f, molecule: e.target.value })} placeholder="e.g. from the brand list" /></Field>
          <Field label="Therapy area"><Select disabled={ro} value={f.therapy_area} onChange={(e) => setF({ ...f, therapy_area: e.target.value })}><option value="">—</option>{tax?.therapy_areas.map((t) => <option key={t}>{t}</option>)}</Select></Field>
          <Field label="Plant / site"><Select disabled={ro} value={f.plant} onChange={(e) => setF({ ...f, plant: e.target.value })}><option value="">—</option>{tax?.plants.map((t) => <option key={t}>{t}</option>)}</Select></Field>
          <Field label="Counterparty"><Input disabled={ro} value={f.counterparty} onChange={(e) => setF({ ...f, counterparty: e.target.value })} /></Field>
          <Field label="Counterparty role"><Select disabled={ro} value={f.counterparty_role} onChange={(e) => setF({ ...f, counterparty_role: e.target.value })}><option value="">—</option>{tax?.counterparty_roles.map((t) => <option key={t}>{t}</option>)}</Select></Field>
        </div>
        {!ro && <div className="mt-5 flex justify-end"><Button loading={save.isPending} onClick={() => save.mutate(undefined)}><Save /> Save details</Button></div>}
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ related documents */
interface LinkRow { id: string; relation: string; label: string; note: string; created_at: string;
  other: { id: string; title: string; agreement_code: string; agreement_type: string | null; status: string | null; expiry_date: string | null; visible: boolean } }

export function RelatedTab({ ag }: { ag: AgreementDetail }) {
  const nav = useNavigate();
  const { data: tax } = useTaxonomy();
  const links = useQuery({ queryKey: ["links", ag.id], queryFn: () => api.get<{ items: LinkRow[]; can_edit: boolean }>(`/agreements/${ag.id}/links`) });
  const [f, setF] = useState({ relation: "amendment", target_id: "", note: "" });
  const add = useAction(() => api.post(`/agreements/${ag.id}/links`, f), { success: "Documents linked", invalidate: [["links"]], onSuccess: () => setF({ ...f, target_id: "", note: "" }) });
  const remove = useAction((id: string) => api.del(`/agreement-links/${id}`), { success: "Link removed", invalidate: [["links"]] });
  if (links.isError) return <div className="p-4"><ErrorState error={links.error} onRetry={() => links.refetch()} /></div>;
  return (
    <div className="mx-auto max-w-4xl space-y-4 p-4 sm:p-6">
      <div>
        <h3 className="text-sm font-semibold text-slate-900">Related documents</h3>
        <p className="text-xs text-slate-500">Read a contract together with its amendments, quality agreement, schedules and renewals.</p>
      </div>
      {links.isLoading ? <Skeleton className="h-24" /> : links.data?.items.length === 0 ? <Card><EmptyState title="No linked documents yet" description="Link an amendment, quality agreement or renewal below." /></Card> : (
        <Card><ul className="divide-y">{links.data?.items.map((l) => (
          <li key={l.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
            <Badge tone="blue" className="shrink-0">{l.label}</Badge>
            <button disabled={!l.other.visible} onClick={() => nav(`/agreements/${l.other.id}`)} className="min-w-0 flex-1 text-left disabled:cursor-default">
              <p className="truncate text-sm font-medium text-slate-900 hover:text-primary">{l.other.title}</p>
              <p className="text-xs text-slate-500">{l.other.agreement_code}{l.other.agreement_type && ` · ${l.other.agreement_type}`}{l.other.expiry_date && ` · Expires ${fmtDate(l.other.expiry_date)}`}{l.note && ` · ${l.note}`}</p>
            </button>
            {l.other.status && <StatusBadge status={l.other.status} />}
            {l.other.visible && <Button variant="ghost" size="iconSm" aria-label="Open" onClick={() => nav(`/agreements/${l.other.id}`)}><ExternalLink /></Button>}
            {links.data?.can_edit && <Button variant="ghost" size="iconSm" aria-label="Remove link" onClick={() => remove.mutate(l.id)}><Trash2 /></Button>}
          </li>))}</ul></Card>)}
      {links.data?.can_edit && (
        <Card className="p-4">
          <p className="mb-3 text-sm font-medium">Link another document</p>
          <div className="grid gap-3 sm:grid-cols-[1fr_1.4fr]">
            <Field label="This document is…"><Select value={f.relation} onChange={(e) => setF({ ...f, relation: e.target.value })}>{tax?.relations.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}</Select></Field>
            <Field label="…this document"><AgreementPicker value={f.target_id} onChange={(id) => setF({ ...f, target_id: id })} filter={(o) => o.id !== ag.id} placeholder="Select…" /></Field>
            <div className="sm:col-span-2"><Field label="Note"><Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} placeholder="Optional, e.g. Amendment 2 extends the term" /></Field></div>
          </div>
          <div className="mt-3 flex justify-end"><Button disabled={!f.target_id} loading={add.isPending} onClick={() => add.mutate(undefined)}><Link2 /> Link</Button></div>
        </Card>)}
    </div>
  );
}

/* ------------------------------------------------------------------ signed copy check */
interface Diff { change_type: string; category: string | null; base_clause_ref: string | null; target_clause_ref: string | null; title: string | null;
  base_text: string | null; target_text: string | null; is_material: boolean }
interface SignedCheck { state: "no_signed_copy" | "no_base" | "processing" | "match" | "differences"; signed_version?: number; base_version?: number | null;
  basis?: "approved" | "previous" | "none"; differences?: Diff[]; material?: number }

const CHANGE: Record<string, string> = { added: "Added in signed copy", deleted: "Missing from signed copy", modified: "Wording changed", moved: "Moved and changed" };

export function SignedCheckTab({ ag }: { ag: AgreementDetail }) {
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["signed-check", ag.id, ag.current_version_id], queryFn: () => api.get<SignedCheck>(`/agreements/${ag.id}/signed-check`),
    refetchInterval: (x) => (x.state.data?.state === "processing" ? 2000 : false) });
  const uploadBtn = ag.capabilities.upload && <Button variant="secondary" onClick={() => nav(`/upload?agreement=${ag.id}&signed=1`)}><Upload /> Upload signed copy</Button>;
  if (q.isError) return <div className="p-4"><ErrorState error={q.error} onRetry={() => q.refetch()} /></div>;
  if (q.isLoading || !q.data) return <div className="p-6"><Skeleton className="h-32" /></div>;
  const d = q.data;
  const basis = d.basis === "approved" ? `the approved version (v${d.base_version})` : `the last draft (v${d.base_version}); no approval is on record yet`;
  return (
    <div className="mx-auto max-w-5xl space-y-4 p-4 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><h3 className="text-sm font-semibold text-slate-900">Signed copy check</h3>
          <p className="text-xs text-slate-500">Did the counterparty sign exactly what legal approved? Spacing, punctuation and scan noise are ignored.</p></div>
        {d.state !== "no_signed_copy" && uploadBtn}
      </div>
      {d.state === "no_signed_copy" && <Card><EmptyState title="No signed copy uploaded yet" description="When the signed contract comes back, upload it here (Word, PDF or a scan). The system checks it against the approved version." action={uploadBtn || undefined} /></Card>}
      {d.state === "no_base" && <Card className="p-4 text-sm text-slate-600">The signed copy is the only version, so there is nothing to compare it with.</Card>}
      {d.state === "processing" && <Card className="flex items-center gap-2 p-4 text-sm text-slate-600"><Loader2 className="h-4 w-4 animate-spin" />Reading the signed copy…</Card>}
      {d.state === "match" && (
        <div className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
          <div><p className="text-sm font-semibold text-emerald-900">The signed copy (v{d.signed_version}) matches {basis}.</p>
            <p className="text-[0.8125rem] text-emerald-800">No wording changes were found. It is safe to file.</p></div>
        </div>)}
      {d.state === "differences" && d.differences && <>
        <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-red-600" />
          <div className="flex-1"><p className="text-sm font-semibold text-red-900">The signed copy (v{d.signed_version}) differs from {basis}.</p>
            <p className="text-[0.8125rem] text-red-800">{d.differences.length} clause(s) changed, {d.material} of them material. Do not file it until legal has checked these.</p></div>
          <Button size="sm" variant="secondary" onClick={() => nav(`/review/compare?agreement=${ag.id}`)}><GitCompare /> Full comparison</Button>
        </div>
        <div className="space-y-3">{d.differences.map((x, i) => (
          <Card key={i} className="overflow-hidden">
            <div className="flex flex-wrap items-center gap-2 border-b bg-slate-50 px-4 py-2">
              <span className="text-sm font-medium">{x.target_clause_ref ?? x.base_clause_ref} {x.title}</span>
              <Badge tone={x.change_type === "modified" ? "amber" : "red"}>{CHANGE[x.change_type] ?? x.change_type}</Badge>
              {x.is_material && <Badge tone="red">Material</Badge>}
            </div>
            <div className="grid gap-px bg-slate-100 sm:grid-cols-2">
              <div className="bg-white p-4"><p className="mb-1 text-[0.6875rem] font-semibold uppercase text-slate-400">Approved (v{d.base_version})</p><p className="text-[0.8125rem] leading-relaxed text-slate-700">{x.base_text || <em className="text-slate-400">Not present</em>}</p></div>
              <div className="bg-white p-4"><p className="mb-1 text-[0.6875rem] font-semibold uppercase text-slate-400">Signed (v{d.signed_version})</p><p className="text-[0.8125rem] leading-relaxed text-slate-900">{x.target_text || <em className="text-slate-400">Not present</em>}</p></div>
            </div>
          </Card>))}</div>
      </>}
    </div>
  );
}
