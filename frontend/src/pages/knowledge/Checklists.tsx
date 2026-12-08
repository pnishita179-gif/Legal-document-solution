import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, ListChecks, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Checkbox, EmptyState, Field, Input, PageHeader, Select } from "@/components/ui";
import { api } from "@/services/api";
import { useAgreementTypes } from "@/hooks";
import { useAuth } from "@/services/auth";
import { CATEGORY_LABELS, catLabel } from "@/utils/format";

interface Item { id?: string; clause_category: string; title: string; is_mandatory: boolean; guidance: string; required_terms: string[] }
interface Checklist { id: string; name: string; agreement_type: string; description: string; is_active: boolean; items: Item[] }

export default function Checklists() {
  const { can } = useAuth();
  const editable = can("checklists.manage");
  const { data: types } = useAgreementTypes();
  const list = useQuery({ queryKey: ["checklists"], queryFn: () => api.get<Checklist[]>("/checklists") });
  const [sel, setSel] = useState<string | "new" | null>(null);
  const [draft, setDraft] = useState<Omit<Checklist, "id"> | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (sel === "new") setDraft({ name: "", agreement_type: types?.[0] ?? "Vendor Agreement", description: "", is_active: true, items: [] });
    else { const c = list.data?.find((x) => x.id === sel); if (c) setDraft(structuredClone(c)); }
  }, [sel, list.data, types]);
  const upd = (i: number, patch: Partial<Item>) => setDraft((d) => d && { ...d, items: d.items.map((it, j) => (j === i ? { ...it, ...patch } : it)) });
  const move = (i: number, dir: number) => setDraft((d) => { if (!d) return d; const items = [...d.items]; const [x] = items.splice(i, 1); items.splice(Math.max(0, Math.min(items.length, i + dir)), 0, x); return { ...d, items }; });
  const save = async () => {
    if (!draft?.name) return toast.error("Name is required");
    setSaving(true);
    try {
      const body = { ...draft, items: draft.items.map(({ id: _id, ...r }) => r) };
      const r = sel === "new" ? await api.post<Checklist>("/checklists", body) : await api.put<Checklist>(`/checklists/${sel}`, body);
      toast.success("Checklist saved — applies to the next analysis"); await list.refetch(); setSel(r.id);
    } catch (e) { toast.error((e as Error).message); } finally { setSaving(false); }
  };
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Required clauses" description="For each type of contract, the clauses it must (or should) contain. Contracts missing one of these are flagged automatically."
        actions={editable && <Button onClick={() => setSel("new")}><Plus /> New checklist</Button>} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card><ul className="divide-y">{list.data?.map((c) => (
          <li key={c.id}><button onClick={() => setSel(c.id)} className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${sel === c.id ? "bg-primary-soft" : ""}`}>
            <p className="text-sm font-medium">{c.name}</p><p className="text-xs text-slate-500">{c.agreement_type} · {c.items.filter((i) => i.is_mandatory).length} mandatory / {c.items.length} items{!c.is_active && " · inactive"}</p></button></li>))}</ul></Card>
        <div className="lg:col-span-2">{!draft ? <Card><EmptyState icon={<ListChecks className="h-6 w-6" />} title="Select a checklist" /></Card> : (
          <Card><CardHeader title={sel === "new" ? "New checklist" : draft.name} actions={editable && <Button loading={saving} onClick={save}>Save</Button>} />
            <CardBody className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Name"><Input disabled={!editable} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></Field>
                <Field label="Agreement type"><Select disabled={!editable} value={draft.agreement_type} onChange={(e) => setDraft({ ...draft, agreement_type: e.target.value })}>{[...(types ?? []), "Default"].map((t) => <option key={t}>{t}</option>)}</Select></Field>
                <div className="flex items-end pb-2"><Checkbox disabled={!editable} label="Active" checked={draft.is_active} onChange={(e) => setDraft({ ...draft, is_active: e.target.checked })} /></div>
              </div>
              <table className="w-full text-sm"><thead><tr className="border-b text-left text-[0.71875rem] uppercase text-slate-500"><th className="py-2">Clause</th><th className="py-2">Category</th><th className="py-2">Mandatory</th><th className="py-2">Required terms (regex)</th><th /></tr></thead>
                <tbody>{draft.items.map((it, i) => (
                  <tr key={i} className="border-b">
                    <td className="py-2 pr-2"><Input disabled={!editable} value={it.title} onChange={(e) => upd(i, { title: e.target.value })} /></td>
                    <td className="py-2 pr-2">{editable ? <Select value={it.clause_category} onChange={(e) => upd(i, { clause_category: e.target.value })}>{Object.entries(CATEGORY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select> : <Badge>{catLabel(it.clause_category)}</Badge>}</td>
                    <td className="py-2 pr-2"><input type="checkbox" disabled={!editable} checked={it.is_mandatory} onChange={(e) => upd(i, { is_mandatory: e.target.checked })} aria-label="Mandatory" /></td>
                    <td className="py-2 pr-2"><Input disabled={!editable} value={it.required_terms.join(" ; ")} placeholder="e.g. notice" onChange={(e) => upd(i, { required_terms: e.target.value.split(";").map((s) => s.trim()).filter(Boolean) })} /></td>
                    <td className="whitespace-nowrap py-2">{editable && <><Button size="iconSm" variant="ghost" aria-label="Move up" onClick={() => move(i, -1)}><ArrowUp /></Button><Button size="iconSm" variant="ghost" aria-label="Move down" onClick={() => move(i, 1)}><ArrowDown /></Button>
                      <Button size="iconSm" variant="ghost" aria-label="Remove" onClick={() => setDraft({ ...draft, items: draft.items.filter((_, j) => j !== i) })}><Trash2 /></Button></>}</td>
                  </tr>))}</tbody></table>
              {editable && <Button variant="secondary" size="sm" onClick={() => setDraft({ ...draft, items: [...draft.items, { clause_category: "payment", title: "New item", is_mandatory: true, guidance: "", required_terms: [] }] })}><Plus /> Add item</Button>}
            </CardBody></Card>)}</div>
      </div>
    </div>
  );
}
