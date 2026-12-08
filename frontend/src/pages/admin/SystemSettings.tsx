import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RotateCcw, Save } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, PageHeader, Textarea } from "@/components/ui";
import { ModeBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { useAuth } from "@/services/auth";
import type { SystemStatus } from "@/types";

interface Setting { key: string; value: unknown; description: string; is_default: boolean }

function SettingRow({ s, editable, onSaved }: { s: Setting; editable: boolean; onSaved: () => void }) {
  const isText = typeof s.value === "string";
  const [val, setVal] = useState(isText ? (s.value as string) : JSON.stringify(s.value, null, 2));
  const [busy, setBusy] = useState(false);
  const save = async () => {
    let value: unknown = val;
    if (!isText) { try { value = JSON.parse(val); } catch { return toast.error("Value must be valid JSON"); } }
    setBusy(true);
    try { await api.put(`/settings/${s.key}`, { value }); toast.success(`${s.key} saved`); onSaved(); } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };
  const reset = async () => { try { await api.del(`/settings/${s.key}`); toast.success("Reset to default"); onSaved(); } catch (e) { toast.error((e as Error).message); } };
  return (
    <div className="border-b px-5 py-4 last:border-0">
      <div className="mb-1 flex flex-wrap items-center gap-2"><span className="font-mono text-[0.8125rem] font-medium">{s.key}</span>{s.is_default ? <Badge>Default</Badge> : <Badge tone="blue">Customised</Badge>}
        {editable && <span className="ml-auto flex gap-1">{!s.is_default && <Button size="sm" variant="ghost" onClick={reset}><RotateCcw /> Reset</Button>}<Button size="sm" loading={busy} onClick={save}><Save /> Save</Button></span>}</div>
      <p className="mb-2 text-xs text-slate-500">{s.description}</p>
      <Textarea disabled={!editable} rows={isText && s.key.startsWith("prompt.") ? 6 : 3} className="font-mono text-xs" value={val} onChange={(e) => setVal(e.target.value)} />
    </div>
  );
}

export default function SystemSettings() {
  const { can } = useAuth();
  const q = useQuery({ queryKey: ["settings"], queryFn: () => api.get<{ settings: Setting[]; system: SystemStatus }>("/settings") });
  const sys = q.data?.system;
  const general = q.data?.settings.filter((s) => !s.key.startsWith("prompt.")) ?? [];
  const prompts = q.data?.settings.filter((s) => s.key.startsWith("prompt.")) ?? [];
  return (
    <div className="mx-auto max-w-5xl space-y-4 p-4 sm:p-6">
      <PageHeader title="System" description="How the system is set up, general settings, and the instructions given to the AI. Passwords and keys live in the .env file and are never shown here." />
      <Card><CardHeader title="Environment" /><CardBody className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
        {sys && [["AI mode", <ModeBadge key="m" mode={sys.ai_mode === "watsonx" ? "watsonx" : "demo"} />], ["watsonx model", sys.watsonx_configured ? sys.watsonx_model : "Not configured"], ["Embedding model", sys.embedding_model],
          ["Document search", sys.search_backend], ["File storage", sys.storage_backend], ["Background jobs", sys.background_jobs],
          ["SMTP email", sys.smtp_configured ? "Configured" : "Not configured"], ["OCR (Tesseract)", sys.ocr_available ? "Available" : "Not installed"], ["Max upload", `${sys.max_upload_mb} MB`]].map(([k, v]) => (
          <div key={k as string} className="rounded-md border px-3 py-2"><p className="text-[0.6875rem] uppercase text-slate-400">{k}</p><div className="font-medium">{v}</div></div>))}
      </CardBody></Card>
      <Card><CardHeader title="Application settings" />{general.map((s) => <SettingRow key={s.key} s={s} editable={can("settings.manage") || (s.key.startsWith("risk.") && can("risk_rules.manage"))} onSaved={() => q.refetch()} />)}</Card>
      <Card><CardHeader title="AI prompt templates" description="Placeholders in {braces} must be preserved. Uploaded content is always wrapped as untrusted data, and outputs are validated against JSON schemas." />
        {prompts.map((s) => <SettingRow key={s.key} s={s} editable={can("settings.manage") || can("risk_rules.manage")} onSaved={() => q.refetch()} />)}</Card>
    </div>
  );
}
