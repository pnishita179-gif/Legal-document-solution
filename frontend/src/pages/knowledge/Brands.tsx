import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileUp, Pencil, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, Checkbox, ConfirmDialog, DataTable, Dialog, EmptyState, Field, Input, PageHeader, Select, type Column } from "@/components/ui";
import { api } from "@/services/api";
import { useAction, useBrands, useTaxonomy } from "@/hooks";
import { useAuth } from "@/services/auth";
import type { Brand } from "@/types";

const EMPTY = { name: "", molecule: "", therapy_area: "", source: "", is_active: true };

export default function Brands() {
  const nav = useNavigate();
  const { can } = useAuth();
  const manage = can("clauses.manage");
  const { data: tax } = useTaxonomy();
  const list = useBrands();
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<Brand | "new" | null>(null);
  const [f, setF] = useState(EMPTY);
  const [del, setDel] = useState<Brand | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const open = (b: Brand | "new") => { setEdit(b); setF(b === "new" ? EMPTY : { name: b.name, molecule: b.molecule, therapy_area: b.therapy_area ?? "", source: b.source, is_active: b.is_active }); };
  const save = useAction(() => { const body = { ...f, therapy_area: f.therapy_area || null };
    return edit === "new" ? api.post("/brands", body) : api.put(`/brands/${(edit as Brand).id}`, body); },
    { success: "Brand saved", invalidate: [["brands"]], onSuccess: () => setEdit(null) });
  const remove = useAction((id: string) => api.del(`/brands/${id}`), { success: "Brand deleted", invalidate: [["brands"]], onSuccess: () => setDel(null) });
  const importCsv = async (fl: File) => {
    const fd = new FormData(); fd.append("file", fl);
    try {
      const r = await api.upload<{ created: number; updated: number; skipped: number }>("/brands/import", fd);
      toast.success(`${r.created} added, ${r.updated} updated${r.skipped ? `, ${r.skipped} skipped` : ""}`); list.refetch();
    } catch (e) { toast.error((e as Error).message); }
  };
  const rows = (list.data ?? []).filter((b) => !q || `${b.name} ${b.molecule} ${b.therapy_area ?? ""}`.toLowerCase().includes(q.toLowerCase()));
  const cols: Column<Brand>[] = [
    { key: "name", header: "Brand", cell: (b) => <span className="font-medium text-slate-900">{b.name}</span> },
    { key: "molecule", header: "Molecule", cell: (b) => b.molecule || <span className="text-slate-300">—</span> },
    { key: "therapy_area", header: "Therapy area", cell: (b) => b.therapy_area ?? <span className="text-slate-300">—</span> },
    { key: "source", header: "Source", cell: (b) => <span className="text-xs text-slate-500">{b.source || "—"}</span> },
    { key: "documents", header: "Documents", cell: (b) => b.documents ? <button className="text-primary hover:underline" onClick={(e) => { e.stopPropagation(); nav(`/agreements?brand=${encodeURIComponent(b.name)}`); }}>{b.documents}</button> : <span className="text-slate-400">0</span> },
    { key: "is_active", header: "", cell: (b) => !b.is_active && <Badge>Inactive</Badge> },
    { key: "actions", header: "", cell: (b) => manage && <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
      <Button variant="ghost" size="iconSm" aria-label="Edit" onClick={() => open(b)}><Pencil /></Button>
      <Button variant="ghost" size="iconSm" aria-label="Delete" onClick={() => setDel(b)}><Trash2 /></Button></div> },
  ];
  return (
    <div className="mx-auto max-w-[1200px] p-4 sm:p-6">
      <PageHeader title="Brands" description="The brand master list. When a document names a brand on this list, the system tags it with the brand, its therapy area and molecule, so you can find every contract for a brand in one click."
        actions={manage && <>
          <input ref={file} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => { const fl = e.target.files?.[0]; if (fl) importCsv(fl); e.target.value = ""; }} />
          <Button variant="secondary" onClick={() => file.current?.click()}><FileUp /> Import CSV</Button>
          <Button onClick={() => open("new")}><Plus /> New brand</Button></>} />
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2 border-b p-3">
          <Input className="w-64" placeholder="Search brand, molecule, therapy" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search brands" />
          {manage && <p className="text-xs text-slate-500">CSV columns: <code>name, molecule, therapy_area, source</code>. Existing brands are updated.</p>}
        </div>
        <DataTable columns={cols} rows={rows} loading={list.isLoading} onRowClick={manage ? open : undefined}
          empty={<EmptyState title="No brands yet" description="Add brands one by one, or import the full list as a CSV file." />} />
      </Card>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={edit === "new" ? "New brand" : "Edit brand"}
        footer={<><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button disabled={f.name.trim().length < 2} loading={save.isPending} onClick={() => save.mutate(undefined)}>Save</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Brand name" required><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Therapy area"><Select value={f.therapy_area} onChange={(e) => setF({ ...f, therapy_area: e.target.value })}><option value="">—</option>{tax?.therapy_areas.map((t) => <option key={t}>{t}</option>)}</Select></Field>
          <Field label="Molecule"><Input value={f.molecule} onChange={(e) => setF({ ...f, molecule: e.target.value })} /></Field>
          <Field label="Source" hint="e.g. Own brand, Acquired from Bayer"><Input value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} /></Field>
          <div className="sm:col-span-2"><Checkbox checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} label="Active (used to tag new uploads)" /></div>
        </div>
      </Dialog>
      <ConfirmDialog open={!!del} onOpenChange={(o) => !o && setDel(null)} danger title={`Delete ${del?.name}?`} confirmLabel="Delete" loading={remove.isPending}
        message="Documents already tagged with this brand keep the tag. New uploads will no longer be tagged with it. To stop tagging but keep the record, mark it inactive instead."
        onConfirm={() => del && remove.mutate(del.id)} />
    </div>
  );
}
