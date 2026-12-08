import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Archive, CheckCircle2, FileText, Upload } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Dialog, EmptyState, Field, FileDropzone, Input, PageHeader, Select, Skeleton, Textarea } from "@/components/ui";
import { StatusBadge } from "@/components/common/domain";
import { FilterChip } from "@/components/common/FilterChip";
import { api } from "@/services/api";
import { useAction, useAgreementTypes } from "@/hooks";
import { useAuth } from "@/services/auth";
import { catLabel, fmtDate } from "@/utils/format";

interface TVersion { id: string; version_number: number; status: string; change_note: string; approved_at: string | null; clause_count: number; created_at: string }
interface Template { id: string; name: string; agreement_type: string; description: string; status: string; is_demo: boolean; current_version: number | null; versions: TVersion[]; clauses?: { clause_ref: string; title: string; category: string; text: string }[] }

export default function Templates() {
  const { can } = useAuth();
  const { data: types } = useAgreementTypes();
  const [type, setType] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const [up, setUp] = useState<{ template?: Template } | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [form, setForm] = useState({ name: "", agreement_type: "Vendor Agreement", description: "", change_note: "" });
  const [busy, setBusy] = useState(false);
  const list = useQuery({ queryKey: ["templates", type], queryFn: () => api.get<Template[]>(`/templates${type ? `?agreement_type=${encodeURIComponent(type)}` : ""}`) });
  const detail = useQuery({ queryKey: ["template", sel], enabled: !!sel, queryFn: () => api.get<Template>(`/templates/${sel}`) });
  const approve = useAction((v: { t: string; v: string }) => api.post(`/templates/${v.t}/versions/${v.v}/approve`), { success: "Template approved", invalidate: [["templates"], ["template"]] });
  const archive = useAction((t: string) => api.post(`/templates/${t}/archive`), { success: "Template archived", invalidate: [["templates"], ["template"]] });
  const submit = async () => {
    if (!files[0]) return toast.error("Choose a DOCX or PDF");
    const fd = new FormData();
    fd.append("file", files[0]);
    fd.append("name", up?.template?.name ?? form.name); fd.append("agreement_type", up?.template?.agreement_type ?? form.agreement_type);
    fd.append("description", form.description); fd.append("change_note", form.change_note);
    if (up?.template) fd.append("template_id", up.template.id);
    setBusy(true);
    try { const t = await api.upload<Template>("/templates", fd); toast.success("Template version uploaded (draft)"); setUp(null); setFiles([]); setSel(t.id); list.refetch(); }
    catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };
  const t = detail.data;
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Standard templates" description="Your company’s approved contract templates. Each new contract is compared with the template for its type, and differences are flagged. A new upload is a draft until someone approves it."
        actions={can("templates.manage") && <Button onClick={() => setUp({})}><Upload /> Upload template</Button>} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card><div className="border-b p-3"><FilterChip label="Agreement type" value={type} onChange={setType} options={(types ?? []).map((x) => ({ value: x, label: x }))} /></div>
          {list.isLoading ? <Skeleton className="m-4 h-40" /> : list.data?.length === 0 ? <EmptyState title="No templates" /> : (
            <ul className="divide-y">{list.data?.map((x) => (
              <li key={x.id}><button onClick={() => setSel(x.id)} className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${sel === x.id ? "bg-primary-soft" : ""}`}>
                <div className="flex items-center justify-between gap-2"><p className="text-sm font-medium">{x.name}</p><StatusBadge status={x.status === "approved" ? "approved" : x.status === "archived" ? "archived" : "pending"} label={x.status} /></div>
                <p className="text-xs text-slate-500">{x.agreement_type} · v{x.current_version ?? x.versions.length}{x.is_demo && " · demo"}</p></button></li>))}</ul>)}
        </Card>
        <div className="lg:col-span-2">
          {!t ? <Card><EmptyState icon={<FileText className="h-6 w-6" />} title="Select a template" /></Card> : (
            <Card><CardHeader title={t.name} description={`${t.agreement_type} · ${t.description}`}
              actions={can("templates.manage") && <><Button size="sm" variant="secondary" onClick={() => setUp({ template: t })}><Upload /> New version</Button>
                {t.status !== "archived" && <Button size="sm" variant="ghost" onClick={() => archive.mutate(t.id)}><Archive /> Archive</Button>}</>} />
              <CardBody className="space-y-4">
                <div><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Versions</p>
                  <ul className="space-y-2">{t.versions.map((v) => (
                    <li key={v.id} className="flex flex-wrap items-center gap-2 rounded-md border px-3 py-2 text-sm"><b>v{v.version_number}</b><Badge tone={v.status === "approved" ? "green" : "neutral"}>{v.status}</Badge>
                      <span className="text-xs text-slate-500">{v.clause_count} clauses · {fmtDate(v.created_at)}{v.approved_at && ` · approved ${fmtDate(v.approved_at)}`}</span><span className="text-xs text-slate-600">{v.change_note}</span>
                      {can("clauses.approve") && v.status !== "approved" && <Button size="sm" className="ml-auto" loading={approve.isPending} onClick={() => approve.mutate({ t: t.id, v: v.id })}><CheckCircle2 /> Approve</Button>}</li>))}</ul></div>
                <div><p className="mb-2 text-xs font-semibold uppercase text-slate-500">Standard clauses</p>
                  <div className="space-y-2">{t.clauses?.filter((c) => c.category !== "preamble").map((c) => (
                    <div key={c.clause_ref} className="rounded-md border p-3"><p className="text-sm font-medium">{c.clause_ref}. {c.title} <Badge tone="blue">{catLabel(c.category)}</Badge></p><p className="mt-1 text-[0.8125rem] text-slate-600">{c.text}</p></div>))}</div></div>
              </CardBody></Card>)}
        </div>
      </div>
      <Dialog open={!!up} onOpenChange={(o) => !o && setUp(null)} title={up?.template ? `New version of ${up.template.name}` : "Upload template"}
        footer={<><Button variant="secondary" onClick={() => setUp(null)}>Cancel</Button><Button loading={busy} onClick={submit}>Upload</Button></>}>
        <div className="space-y-3">
          {!up?.template && <div className="grid gap-3 sm:grid-cols-2"><Field label="Name" required><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
            <Field label="Agreement type"><Select value={form.agreement_type} onChange={(e) => setForm({ ...form, agreement_type: e.target.value })}>{types?.map((x) => <option key={x}>{x}</option>)}</Select></Field>
            <div className="sm:col-span-2"><Field label="Description"><Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field></div></div>}
          <Field label="Change note"><Input value={form.change_note} onChange={(e) => setForm({ ...form, change_note: e.target.value })} /></Field>
          <FileDropzone files={files} onFiles={setFiles} multiple={false} />
        </div>
      </Dialog>
    </div>
  );
}
