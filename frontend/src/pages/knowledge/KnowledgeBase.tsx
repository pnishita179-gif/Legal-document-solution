import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Checkbox, ConfirmDialog, Dialog, EmptyState, Field, FileDropzone, Input, PageHeader, Select, Skeleton, Textarea } from "@/components/ui";
import { StatusBadge } from "@/components/common/domain";
import { FilterChip } from "@/components/common/FilterChip";
import { api } from "@/services/api";
import { useAction, useDepartments } from "@/hooks";
import { useAuth } from "@/services/auth";
import { fmtDate, titleCase } from "@/utils/format";

interface KDoc { id: string; title: string; doc_type: string; description: string; approval_status: string; is_current: boolean; access_level: string; index_status: string; indexed_at: string | null; chunk_count: number; error: string | null; is_demo: boolean; created_at: string; has_file: boolean }
const TYPES = ["policy", "guideline", "template", "approved_agreement", "historical_agreement", "clause", "checklist"];

export default function KnowledgeBase() {
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const sel = params.get("doc");
  const [type, setType] = useState("");
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [up, setUp] = useState(false);
  const [del, setDel] = useState<KDoc | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [form, setForm] = useState({ title: "", doc_type: "policy", description: "", access_level: "all", department_id: "", is_current: true });
  const [busy, setBusy] = useState(false);
  const { data: depts } = useDepartments();
  const list = useQuery({ queryKey: ["kb", type], queryFn: () => api.get<KDoc[]>(`/knowledge-base?doc_type=${type}`), refetchInterval: (q) => (q.state.data?.some((d) => ["pending", "indexing"].includes(d.index_status)) ? 1500 : false) });
  const detail = useQuery({ queryKey: ["kb-doc", sel], enabled: !!sel, queryFn: () => api.get<KDoc & { preview: string; chunks: { index: number; clause_ref: string; text: string; embedding_model: string }[] }>(`/knowledge-base/${sel}`) });
  const results = useQuery({ queryKey: ["kb-search", search], enabled: search.length > 2, queryFn: () => api.get<{ chunk_id: string; document_id: string; title: string; doc_type: string; clause_title: string; text: string; score: number }[]>(`/knowledge-base/search?q=${encodeURIComponent(search)}`) });
  const reindex = useAction((id: string) => api.post(`/knowledge-base/${id}/reindex`), { success: "Re-indexing started", invalidate: [["kb"], ["kb-doc"]] });
  const remove = useAction((id: string) => api.del(`/knowledge-base/${id}`), { success: "Document removed from the knowledge base", invalidate: [["kb"]], onSuccess: () => { setDel(null); setParams({}); } });
  const submit = async () => {
    if (!files[0] || !form.title) return toast.error("Title and file are required");
    const fd = new FormData(); fd.append("file", files[0]);
    Object.entries(form).forEach(([k, v]) => v !== "" && fd.append(k, String(v)));
    setBusy(true);
    try { await api.upload("/knowledge-base", fd); toast.success("Uploaded — indexing in background"); setUp(false); setFiles([]); list.refetch(); } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Policies & guidance" description="Company policies, guidelines and approved past contracts. The AI Assistant searches these and quotes them, with a link to the source, when it answers questions."
        actions={can("knowledge.manage") && <Button onClick={() => setUp(true)}><Upload /> Add document</Button>} />
      <Card className="mb-4 p-3"><form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setSearch(query); }}>
        <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Semantic search, e.g. 'maximum liability cap'" aria-label="Semantic search" /><Button type="submit" variant="secondary"><Search /> Search</Button></form>
        {search && <div className="mt-3 space-y-2">{results.isLoading ? <Skeleton className="h-16" /> : results.data?.length === 0 ? <p className="text-sm text-slate-500">No matching passages you can access.</p>
          : results.data?.map((r) => (
            <button key={r.chunk_id} onClick={() => setParams({ doc: r.document_id })} className="block w-full rounded-md border bg-white p-3 text-left hover:border-primary/40">
              <p className="text-sm font-medium">{r.title} <span className="text-xs text-slate-400">· {r.clause_title} · score {r.score}</span></p><p className="line-clamp-2 text-[0.8125rem] text-slate-600">{r.text}</p></button>))}</div>}
      </Card>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card><div className="border-b p-3"><FilterChip label="Document type" value={type} onChange={setType} options={TYPES.map((t) => ({ value: t, label: titleCase(t) }))} /></div>
          <ul className="divide-y">{list.data?.length === 0 && <EmptyState title="No documents" />}
            {list.data?.map((d) => (
              <li key={d.id}><button onClick={() => setParams({ doc: d.id })} className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${sel === d.id ? "bg-primary-soft" : ""}`}>
                <div className="flex items-center justify-between gap-2"><p className="truncate text-sm font-medium">{d.title}</p><StatusBadge status={d.index_status === "indexed" ? "completed" : d.index_status === "failed" ? "failed" : "in_progress"} label={d.index_status} /></div>
                <p className="text-xs text-slate-500">{titleCase(d.doc_type)} · {d.chunk_count} chunks · access: {d.access_level}{!d.is_current && " · historical"}</p></button></li>))}</ul></Card>
        <div className="lg:col-span-2">{!detail.data ? <Card><EmptyState icon={<BookOpen className="h-6 w-6" />} title="Select a document to preview" /></Card> : (
          <Card><CardHeader title={detail.data.title} description={`${titleCase(detail.data.doc_type)} · ${detail.data.approval_status} · indexed ${fmtDate(detail.data.indexed_at, true)}`}
            actions={can("knowledge.manage") && <><Button size="sm" variant="secondary" loading={reindex.isPending} onClick={() => reindex.mutate(detail.data!.id)}><RefreshCw /> Re-index</Button>
              <Button size="sm" variant="outlineDanger" onClick={() => setDel(detail.data!)}><Trash2 /></Button></>} />
            <CardBody className="space-y-4">
              {detail.data.error && <p className="rounded bg-red-50 p-2 text-sm text-red-700">{detail.data.error}</p>}
              <div className="flex flex-wrap gap-2"><Badge>Access: {detail.data.access_level}</Badge>{detail.data.is_current ? <Badge tone="green">Current — preferred in answers</Badge> : <Badge>Historical</Badge>}{detail.data.is_demo && <Badge tone="amber">Demo</Badge>}</div>
              <pre className="max-h-80 overflow-y-auto whitespace-pre-wrap rounded-md bg-slate-50 p-3 font-sans text-[0.8125rem] text-slate-700">{detail.data.preview}</pre>
              <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Chunks ({detail.data.chunks.length})</p>
                <ul className="max-h-60 space-y-1 overflow-y-auto text-xs text-slate-600">{detail.data.chunks.map((c) => <li key={c.index} className="rounded border px-2 py-1"><b>#{c.index}</b> {c.clause_ref} · {c.text.slice(0, 140)}… <span className="text-slate-400">({c.embedding_model})</span></li>)}</ul></div>
            </CardBody></Card>)}</div>
      </div>
      <Dialog open={up} onOpenChange={setUp} title="Add knowledge document" footer={<><Button variant="secondary" onClick={() => setUp(false)}>Cancel</Button><Button loading={busy} onClick={submit}>Upload & index</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2"><Field label="Title" required><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field></div>
          <Field label="Type"><Select value={form.doc_type} onChange={(e) => setForm({ ...form, doc_type: e.target.value })}>{TYPES.map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</Select></Field>
          <Field label="Access"><Select value={form.access_level} onChange={(e) => setForm({ ...form, access_level: e.target.value })}><option value="all">All users</option><option value="legal">Legal team only</option><option value="department">One department</option></Select></Field>
          {form.access_level === "department" && <Field label="Department"><Select value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })}><option value="">Select…</option>{depts?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>}
          <div className="sm:col-span-2"><Checkbox label="Current approved version (preferred over historical documents)" checked={form.is_current} onChange={(e) => setForm({ ...form, is_current: e.target.checked })} /></div>
          <div className="sm:col-span-2"><Field label="Description"><Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field></div>
          <div className="sm:col-span-2"><FileDropzone files={files} onFiles={setFiles} multiple={false} /></div>
        </div>
      </Dialog>
      <ConfirmDialog open={!!del} onOpenChange={(o) => !o && setDel(null)} danger title="Remove from knowledge base?" message={`“${del?.title}” and its vectors will be deleted.`} confirmLabel="Remove" onConfirm={() => del && remove.mutate(del.id)} loading={remove.isPending} />
    </div>
  );
}
