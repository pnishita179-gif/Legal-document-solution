import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Pencil, Plus } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Checkbox, DataTable, Dialog, Field, Input, PageHeader, Select, Textarea, type Column } from "@/components/ui";
import { RiskBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { useAgreementTypes } from "@/hooks";
import { useAuth } from "@/services/auth";
import { CATEGORY_LABELS, catLabel } from "@/utils/format";

interface Rule { id: string; code: string; title: string; category: string; description: string; severity: "High" | "Medium" | "Low"; weight: number; condition_type: string; config: Record<string, unknown>; applies_to: string[]; policy_reference: string; business_impact: string; recommended_action: string; suggested_clause_category: string | null; is_active: boolean }
const EMPTY: Omit<Rule, "id"> = { code: "", title: "", category: "liability", description: "", severity: "Medium", weight: 10, condition_type: "pattern_present", config: { patterns: [] }, applies_to: [], policy_reference: "", business_impact: "", recommended_action: "", suggested_clause_category: null, is_active: true };

export default function RiskConfig() {
  const { can } = useAuth();
  const editable = can("risk_rules.manage");
  const { data: types } = useAgreementTypes();
  const rules = useQuery({ queryKey: ["risk-rules"], queryFn: () => api.get<Rule[]>("/risk-rules") });
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.get<{ settings: { key: string; value: any }[] }>("/settings") });
  const [thr, setThr] = useState({ high: 60, medium: 30 });
  const [mult, setMult] = useState({ High: 1, Medium: 0.6, Low: 0.3 });
  useEffect(() => {
    const s = settings.data?.settings;
    if (s) { setThr(s.find((x) => x.key === "risk.thresholds")?.value ?? thr); setMult(s.find((x) => x.key === "risk.severity_multipliers")?.value ?? mult); }
  }, [settings.data]); // eslint-disable-line react-hooks/exhaustive-deps
  const [edit, setEdit] = useState<(Omit<Rule, "id"> & { id?: string }) | null>(null);
  const [cfgText, setCfgText] = useState("");
  const saveSettings = async () => {
    try { await api.put("/settings/risk.thresholds", { value: thr }); await api.put("/settings/risk.severity_multipliers", { value: mult }); toast.success("Scoring updated — applies to new analyses and re-scored findings"); settings.refetch(); }
    catch (e) { toast.error((e as Error).message); }
  };
  const saveRule = async () => {
    if (!edit) return;
    let config: Record<string, unknown>;
    try { config = JSON.parse(cfgText || "{}"); } catch { return toast.error("Condition configuration must be valid JSON"); }
    const body = { ...edit, config };
    delete (body as { id?: string }).id;
    try { if (edit.id) await api.put(`/risk-rules/${edit.id}`, body); else await api.post("/risk-rules", body); toast.success("Rule saved"); setEdit(null); rules.refetch(); }
    catch (e) { toast.error((e as Error).message); }
  };
  const cols: Column<Rule>[] = [
    { key: "c", header: "Rule", cell: (r) => <div><p className="font-medium">{r.title}</p><p className="font-mono text-[0.6875rem] text-slate-400">{r.code}</p></div> },
    { key: "cat", header: "Category", cell: (r) => catLabel(r.category) },
    { key: "s", header: "Severity", cell: (r) => <RiskBadge level={r.severity} /> },
    { key: "w", header: "Weight", cell: (r) => r.weight },
    { key: "t", header: "Condition", cell: (r) => <Badge>{r.condition_type.replace(/_/g, " ")}</Badge> },
    { key: "a", header: "Applies to", cell: (r) => <span className="text-xs text-slate-500">{r.applies_to.length ? r.applies_to.join(", ") : "All types"}</span> },
    { key: "on", header: "Active", cell: (r) => (r.is_active ? <Badge tone="green">Active</Badge> : <Badge>Off</Badge>) },
    { key: "e", header: "", cell: (r) => editable && <Button size="sm" variant="ghost" onClick={() => { setEdit(r); setCfgText(JSON.stringify(r.config, null, 2)); }}><Pencil /> Edit</Button> },
  ];
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Risk rules" description="What counts as a risk and how serious it is. Each open risk adds points (its weight × a multiplier for High, Medium or Low) to the contract’s risk score, up to 100."
        actions={editable && <Button onClick={() => { setEdit({ ...EMPTY }); setCfgText(JSON.stringify(EMPTY.config, null, 2)); }}><Plus /> New rule</Button>} />
      <Card className="mb-4"><CardHeader title="Scoring thresholds" actions={editable && <Button size="sm" onClick={saveSettings}>Save scoring</Button>} />
        <CardBody className="grid gap-3 sm:grid-cols-5">
          <Field label="High risk ≥"><Input type="number" disabled={!editable} value={thr.high} onChange={(e) => setThr({ ...thr, high: Number(e.target.value) })} /></Field>
          <Field label="Medium risk ≥"><Input type="number" disabled={!editable} value={thr.medium} onChange={(e) => setThr({ ...thr, medium: Number(e.target.value) })} /></Field>
          {(["High", "Medium", "Low"] as const).map((s) => <Field key={s} label={`${s} multiplier`}><Input type="number" step="0.1" disabled={!editable} value={mult[s]} onChange={(e) => setMult({ ...mult, [s]: Number(e.target.value) })} /></Field>)}
        </CardBody></Card>
      <Card><DataTable columns={cols} rows={rules.data ?? []} loading={rules.isLoading} /></Card>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={edit?.id ? `Edit ${edit.code}` : "New risk rule"} size="xl" footer={<><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={saveRule}>Save rule</Button></>}>
        {edit && <div className="grid gap-3 md:grid-cols-3">
          <Field label="Code" hint="UPPER_SNAKE_CASE"><Input disabled={!!edit.id} value={edit.code} onChange={(e) => setEdit({ ...edit, code: e.target.value.toUpperCase() })} /></Field>
          <div className="md:col-span-2"><Field label="Title"><Input value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} /></Field></div>
          <Field label="Category"><Select value={edit.category} onChange={(e) => setEdit({ ...edit, category: e.target.value })}>{Object.entries(CATEGORY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          <Field label="Severity"><Select value={edit.severity} onChange={(e) => setEdit({ ...edit, severity: e.target.value as Rule["severity"] })}><option>High</option><option>Medium</option><option>Low</option></Select></Field>
          <Field label="Weight (0–100)"><Input type="number" value={edit.weight} onChange={(e) => setEdit({ ...edit, weight: Number(e.target.value) })} /></Field>
          <Field label="Condition type"><Select value={edit.condition_type} onChange={(e) => setEdit({ ...edit, condition_type: e.target.value })}>
            <option value="pattern_present">Pattern present</option><option value="clause_missing">Clause missing</option><option value="numeric_threshold">Numeric threshold</option><option value="clause_lacks_terms">Clause lacks terms</option></Select></Field>
          <div className="md:col-span-2"><Field label="Applies to agreement types" hint="Leave all unchecked for every type"><div className="flex flex-wrap gap-3 pt-1">{types?.map((t) => (
            <Checkbox key={t} label={t} checked={edit.applies_to.includes(t)} onChange={(e) => setEdit({ ...edit, applies_to: e.target.checked ? [...edit.applies_to, t] : edit.applies_to.filter((x) => x !== t) })} />))}</div></Field></div>
          <div className="md:col-span-3"><Field label="Condition configuration (JSON)" hint='pattern_present: {"categories":[…],"patterns":[regex…]} · clause_missing: {"category":"…"} · numeric_threshold: {"signal":"payment_days","op":">","value":45} · clause_lacks_terms: {"categories":[…],"required_patterns":[…]}'>
            <Textarea rows={6} className="font-mono text-xs" value={cfgText} onChange={(e) => setCfgText(e.target.value)} /></Field></div>
          <div className="md:col-span-3"><Field label="Description"><Textarea value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field></div>
          <Field label="Policy reference"><Input value={edit.policy_reference} onChange={(e) => setEdit({ ...edit, policy_reference: e.target.value })} /></Field>
          <div className="md:col-span-2"><Field label="Business impact"><Input value={edit.business_impact} onChange={(e) => setEdit({ ...edit, business_impact: e.target.value })} /></Field></div>
          <div className="md:col-span-2"><Field label="Recommended action"><Input value={edit.recommended_action} onChange={(e) => setEdit({ ...edit, recommended_action: e.target.value })} /></Field></div>
          <div className="flex items-end pb-2"><Checkbox label="Active" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} /></div>
        </div>}
      </Dialog>
    </div>
  );
}
