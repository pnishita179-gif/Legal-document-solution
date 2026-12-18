import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Plus, Trash2, Workflow as WfIcon } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Checkbox, EmptyState, Field, Input, PageHeader, Select } from "@/components/ui";
import { StatusBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { useAgreementTypes } from "@/hooks";
import { useAuth } from "@/services/auth";

interface Step { order_index: number; name: string; step_type: "review" | "approval"; role_required: string; is_mandatory: boolean; sla_days: number }
interface Wf { id: string; name: string; agreement_type: string | null; description: string; is_default: boolean; is_active: boolean; rules: Record<string, any>; steps: Step[] }
const ROLES = ["Legal Reviewer", "Finance Reviewer", "Procurement Reviewer", "Compliance Reviewer", "Department User", "Legal Admin"];
/** Role names stay as stored; this is how they read in the workflow. */
const ROLE_LABEL: Record<string, string> = { "Department User": "Business owner", "Legal Admin": "Legal Head" };

export default function Workflows() {
  const { can } = useAuth();
  const editable = can("workflow.assign");
  const { data: types } = useAgreementTypes();
  const q = useQuery({ queryKey: ["workflows"], queryFn: () => api.get<{ workflows: Wf[]; statuses: { value: string; label: string; next: string[] }[] }>("/workflows") });
  const [sel, setSel] = useState<string | null>(null);
  const [draft, setDraft] = useState<Omit<Wf, "id"> | null>(null);
  useEffect(() => { const w = q.data?.workflows.find((x) => x.id === sel) ?? q.data?.workflows[0]; if (w) { setSel(w.id); setDraft(structuredClone(w)); } }, [q.data, sel]);
  const save = async () => {
    if (!draft) return;
    try {
      const r = sel === "new" ? await api.post<Wf>("/workflows", draft) : await api.put<Wf>(`/workflows/${sel}`, draft);
      toast.success("Workflow saved"); await q.refetch(); setSel(r.id);
    } catch (e) { toast.error((e as Error).message); }
  };
  const groups = draft ? [...new Set(draft.steps.map((s) => s.order_index))].sort((a, b) => a - b) : [];
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Approval workflow" description="Who reviews and signs off each type of contract, in what order, and what must be fixed before approval. Steps with the same stage number happen at the same time. The Legal Head always gives the final approval."
        actions={editable && <Button onClick={() => { setSel("new"); setDraft({ name: "New workflow", agreement_type: null, description: "", is_default: false, is_active: true, rules: { block_on_open_high_risks: true, block_on_unresolved_mandatory_comments: true }, steps: [] }); }}><Plus /> New workflow</Button>} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card><ul className="divide-y">{q.data?.workflows.map((w) => (
          <li key={w.id}><button onClick={() => setSel(w.id)} className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${sel === w.id ? "bg-primary-soft" : ""}`}>
            <p className="text-sm font-medium">{w.name} {w.is_default && <Badge tone="blue">Default</Badge>}</p><p className="text-xs text-slate-500">{w.agreement_type ?? "All agreement types"} · {w.steps.length} steps</p></button></li>))}</ul>
          <CardBody className="border-t"><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Lifecycle</p>
            <div className="flex flex-wrap items-center gap-1 text-[0.6875rem]">{["uploaded", "processing", "ai_review_completed", "assigned_for_legal_review", "under_review", "changes_requested", "revised_version_uploaded", "re_analysis", "awaiting_approval", "approved"].map((s, i) => (
              <span key={s} className="flex items-center gap-1">{i > 0 && <ArrowRight className="h-3 w-3 text-slate-300" />}<StatusBadge status={s} label={q.data?.statuses.find((x) => x.value === s)?.label} /></span>))}</div>
            <p className="mt-2 text-xs text-slate-500">Also: Rejected, Archived, Processing Failed.</p></CardBody></Card>
        <div className="lg:col-span-2">{!draft ? <Card><EmptyState icon={<WfIcon className="h-6 w-6" />} title="Select a workflow" /></Card> : (
          <Card><CardHeader title={draft.name} actions={editable && <Button onClick={save}>Save workflow</Button>} />
            <CardBody className="space-y-5">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Name"><Input disabled={!editable} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></Field>
                <Field label="Applies to"><Select disabled={!editable} value={draft.agreement_type ?? ""} onChange={(e) => setDraft({ ...draft, agreement_type: e.target.value || null })}><option value="">All agreement types</option>{types?.map((t) => <option key={t}>{t}</option>)}</Select></Field>
              </div>
              <div><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Approval rules</p><div className="grid gap-2 sm:grid-cols-2">
                <Checkbox disabled={!editable} label="Block approval while High risks are open" checked={!!draft.rules.block_on_open_high_risks} onChange={(e) => setDraft({ ...draft, rules: { ...draft.rules, block_on_open_high_risks: e.target.checked } })} />
                <Checkbox disabled={!editable} label="Block approval while mandatory comments are unresolved" checked={!!draft.rules.block_on_unresolved_mandatory_comments} onChange={(e) => setDraft({ ...draft, rules: { ...draft.rules, block_on_unresolved_mandatory_comments: e.target.checked } })} />
                <Checkbox disabled={!editable} label="Default workflow" checked={draft.is_default} onChange={(e) => setDraft({ ...draft, is_default: e.target.checked })} />
              </div></div>
              <div><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Stages (same stage number = parallel)</p>
                <p className="mb-2 text-xs text-slate-500">When review is complete, the contract goes to every <b>Approval</b> step for sign-off (for example Finance and the business owner). The <b>Legal Head's final approval</b> always comes last and can only be given once every sign-off is in; the Legal Head may skip a sign-off with a reason.</p>
                <div className="flex flex-wrap items-stretch gap-2">{groups.map((g, gi) => (
                  <div key={g} className="flex items-center gap-2">{gi > 0 && <ArrowRight className="h-4 w-4 text-slate-300" />}
                    <div className="space-y-1 rounded-md border bg-slate-50 p-2"><p className="text-[0.625rem] font-semibold uppercase text-slate-400">Stage {g}{draft.steps.filter((s) => s.order_index === g).length > 1 && " · parallel"}</p>
                      {draft.steps.filter((s) => s.order_index === g).map((s) => <div key={s.name} className="rounded bg-white px-2 py-1 text-xs shadow-sm"><b>{s.name}</b><br />{ROLE_LABEL[s.role_required] ?? s.role_required} · {s.sla_days}d</div>)}</div></div>))}</div>
                <table className="mt-3 w-full text-sm"><tbody>{draft.steps.map((s, i) => (
                  <tr key={i} className="border-b"><td className="w-20 py-1.5 pr-2"><Input disabled={!editable} type="number" min={1} value={s.order_index} onChange={(e) => setDraft({ ...draft, steps: draft.steps.map((x, j) => (j === i ? { ...x, order_index: Number(e.target.value) } : x)) })} aria-label="Stage" /></td>
                    <td className="py-1.5 pr-2"><Input disabled={!editable} value={s.name} onChange={(e) => setDraft({ ...draft, steps: draft.steps.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)) })} aria-label="Step name" /></td>
                    <td className="py-1.5 pr-2"><Select disabled={!editable} value={s.step_type} onChange={(e) => setDraft({ ...draft, steps: draft.steps.map((x, j) => (j === i ? { ...x, step_type: e.target.value as Step["step_type"] } : x)) })} aria-label="Type"><option value="review">Review</option><option value="approval">Approval</option></Select></td>
                    <td className="py-1.5 pr-2"><Select disabled={!editable} value={s.role_required} onChange={(e) => setDraft({ ...draft, steps: draft.steps.map((x, j) => (j === i ? { ...x, role_required: e.target.value } : x)) })} aria-label="Role">{ROLES.map((r) => <option key={r} value={r}>{ROLE_LABEL[r] ?? r}</option>)}</Select></td>
                    <td className="w-20 py-1.5 pr-2"><Input disabled={!editable} type="number" min={1} value={s.sla_days} onChange={(e) => setDraft({ ...draft, steps: draft.steps.map((x, j) => (j === i ? { ...x, sla_days: Number(e.target.value) } : x)) })} aria-label="SLA days" /></td>
                    <td>{editable && <Button size="iconSm" variant="ghost" aria-label="Remove step" onClick={() => setDraft({ ...draft, steps: draft.steps.filter((_, j) => j !== i) })}><Trash2 /></Button>}</td></tr>))}</tbody></table>
                {editable && <Button size="sm" variant="secondary" className="mt-2" onClick={() => setDraft({ ...draft, steps: [...draft.steps, { order_index: (groups[groups.length - 1] ?? 0) + 1, name: "New step", step_type: "review", role_required: "Legal Reviewer", is_mandatory: true, sla_days: 3 }] })}><Plus /> Add step</Button>}
              </div>
            </CardBody></Card>)}</div>
      </div>
    </div>
  );
}
